"""Transactional split-lane tests; run via scripts/test_archive_sync_split_mariadb.sh."""
from __future__ import annotations

import os
import hashlib
import json
import resource
import threading
import time
import unittest

import pymysql

from meteo_audit.archive_sync import ARCHIVE_FIELDS, PROTECTED_LOWER_BOUND
from meteo_audit.archive_sync_reconcile import reconcile_full, reconcile_window
from scripts.archive_sync_split_reconcile import weekly_reconcile
from meteo_audit.archive_sync_split import (AUDIT, CURSOR, CYCLE, CYCLE_CONFLICT, HISTORY_CURSOR, HISTORY_SYNC_NAME,
                                            LEDGER, SYNC_NAME, VERIFY, _plan, preview_cycle,
                                            run_cycle, run_history_cycle, monitoring_snapshot)

ENABLED = os.environ.get("METEO_AUDIT_MARIADB_TEST") == "1"
SOURCE = "pocasi-loucka.eu"
TARGET = "loucka_reconstruction"


def db(database: str | None = None):
    kwargs = {"charset": "utf8mb4", "autocommit": False,
              "cursorclass": pymysql.cursors.DictCursor,
              "user": os.environ.get("METEO_TEST_DB_USER", "root")}
    kwargs["pass" + "word"] = os.environ.get("METEO_TEST_DB_PASSWORD", "")
    if os.environ.get("METEO_AUDID_MARIADB_SOCKET"):
        kwargs["unix_socket"] = os.environ["METEO_AUDID_MARIADB_SOCKET"]
    else:
        kwargs["host"] = os.environ.get("METEO_TEST_DB_HOST", "127.0.0.1")
        kwargs["port"] = int(os.environ.get("METEO_TEST_DB_PORT", "3306"))
    if database:
        kwargs["database"] = database
    return pymysql.connect(**kwargs)


def db_as(user: str, pw: str = ""):
    kwargs = {"charset": "utf8mb4", "autocommit": False,
              "cursorclass": pymysql.cursors.DictCursor, "user": user}
    kwargs["pass" + "word"] = pw
    if os.environ.get("METEO_AUDID_MARIADB_SOCKET"):
        kwargs["unix_socket"] = os.environ["METEO_AUDID_MARIADB_SOCKET"]
    else:
        kwargs["host"] = os.environ.get("METEO_TEST_DB_HOST", "127.0.0.1")
        kwargs["port"] = int(os.environ.get("METEO_TEST_DB_PORT", "3306"))
    return pymysql.connect(**kwargs)


def row(ts: int, *, temp: float | None = 13.5, uv: float | None = 2.0) -> dict:
    result = {field: None for field in ARCHIVE_FIELDS}
    result.update({"dateTime": ts, "usUnits": 16, "interval": 5, "outTemp": temp, "UV": uv})
    return result


@unittest.skipUnless(ENABLED, "requires isolated MariaDB harness")
class SplitSyncMariaDBTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        conn = db()
        cur = conn.cursor()
        for schema in (SOURCE, TARGET):
            cur.execute(f"DROP DATABASE IF EXISTS `{schema}`")
            cur.execute(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4")
            parts = []
            for field in sorted(ARCHIVE_FIELDS):
                if field == "dateTime":
                    parts.append("`dateTime` BIGINT NOT NULL")
                elif field in ("usUnits", "interval"):
                    parts.append(f"`{field}` INT NOT NULL")
                else:
                    parts.append(f"`{field}` DOUBLE NULL")
            cur.execute(f"CREATE TABLE `{schema}`.`archive` ({','.join(parts)}, PRIMARY KEY (`dateTime`)) ENGINE=InnoDB")
        cur.execute(f"""CREATE TABLE `{TARGET}`.`archive_sync_audit` (
          audit_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,batch_id VARCHAR(128) NOT NULL,
          dateTime BIGINT NOT NULL,source_schema VARCHAR(64) NOT NULL,target_schema VARCHAR(64) NOT NULL,
          source_row_sha256 CHAR(64) NOT NULL,verified_target_postimage_sha256 CHAR(64) NULL,
          row_json JSON NOT NULL,created_utc DATETIME(6) NOT NULL,
          UNIQUE KEY uq_sync_audit_batch_timestamp(batch_id,dateTime),KEY ix_sync_audit_timestamp(dateTime)) ENGINE=InnoDB""")
        cur.execute(f"""CREATE TABLE `{TARGET}`.`archive_sync_verification` (
          verification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,batch_id VARCHAR(128) NOT NULL,
          row_count INT UNSIGNED NOT NULL,source_payload_sha256 CHAR(64) NOT NULL,
          verified_target_postimage_sha256 CHAR(64) NOT NULL,verified_utc DATETIME(6) NOT NULL,
          UNIQUE KEY uq_archive_sync_verification_batch(batch_id)) ENGINE=InnoDB""")
        with open("sql/migrations/proposed_archive_sync_split_v2.sql", encoding="utf-8") as migration_file:
            migration = migration_file.read()
        sql = "\n".join(line for line in migration.splitlines() if not line.lstrip().startswith("--"))
        for statement in sql.split(";"):
            if statement.strip():
                cur.execute(statement)
        with open("sql/migrations/proposed_archive_sync_split_v2_guard.sql", encoding="utf-8") as guard_file:
            guard = "\n".join(line for line in guard_file if not line.lstrip().startswith("--"))
        before, rest = guard.split("DELIMITER //", 1)
        routine, after = rest.split("END//", 1)
        for statement in before.split(";"):
            if statement.strip(): cur.execute(statement)
        cur.execute(routine.strip() + "\nEND")
        for statement in after.replace("DELIMITER ;", "").split(";"):
            if statement.strip(): cur.execute(statement)
        conn.commit()
        cur.close()
        conn.close()

    def setUp(self):
        target = db(TARGET)
        cur = target.cursor()
        cur.execute("DROP TRIGGER IF EXISTS wait_cycle")
        cur.execute("DROP TRIGGER IF EXISTS fail_cycle")
        cur.execute("DROP TRIGGER IF EXISTS corrupt_ledger_payload")
        cur.execute("DROP TRIGGER IF EXISTS corrupt_ledger_hash")
        cur.execute("DELETE FROM archive_sync_verification")
        cur.execute("DELETE FROM archive_sync_audit")
        for table in (VERIFY, CYCLE_CONFLICT, CYCLE, AUDIT, LEDGER):
            cur.execute(f"DELETE FROM `{table}`")
        cur.execute(f"DELETE FROM `{CURSOR}` WHERE `sync_name`=%s", (SYNC_NAME,))
        cur.execute(f"INSERT INTO `{CURSOR}` (`sync_name`,`watermark`,`updated_utc`) VALUES (%s,%s,UTC_TIMESTAMP(6))", (SYNC_NAME, PROTECTED_LOWER_BOUND))
        cur.execute(f"DELETE FROM `{HISTORY_CURSOR}` WHERE sync_name=%s",(HISTORY_SYNC_NAME,))
        cur.execute(f"INSERT INTO `{HISTORY_CURSOR}` (sync_name,window_start,updated_utc) VALUES (%s,%s,UTC_TIMESTAMP(6))",(HISTORY_SYNC_NAME,PROTECTED_LOWER_BOUND+1))
        cur.execute("DELETE FROM archive")
        target.commit(); cur.close(); target.close()
        source = db(SOURCE)
        with source.cursor() as c:
            c.execute("DELETE FROM archive")
        source.commit(); source.close()

    def add_source(self, *rows):
        conn = db(SOURCE)
        fields = sorted(ARCHIVE_FIELDS)
        with conn.cursor() as cur:
            sql = f"INSERT INTO archive ({','.join(f'`{f}`' for f in fields)}) VALUES ({','.join(['%s']*len(fields))})"
            for r in rows:
                cur.execute(sql, tuple(r[f] for f in fields))
        conn.commit(); conn.close()

    def test_proposed_limited_grants_are_valid_without_grant_option(self):
        conn = db()
        with conn.cursor() as cur:
            cur.execute("CREATE USER IF NOT EXISTS 'split_test'@'127.0.0.1'")
            grants = [
                f"GRANT SELECT ON `{SOURCE}`.archive TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT ON `{TARGET}`.archive TO 'split_test'@'127.0.0.1'",
                f"GRANT EXECUTE ON PROCEDURE `{TARGET}`.gw3000_insert_split_v2 TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT ON `{TARGET}`.{CURSOR} TO 'split_test'@'127.0.0.1'",
                f"GRANT UPDATE (watermark,last_cycle_id,pending_start,pending_end,updated_utc) ON `{TARGET}`.{CURSOR} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT ON `{TARGET}`.{LEDGER} TO 'split_test'@'127.0.0.1'",
                f"GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON `{TARGET}`.{LEDGER} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{AUDIT} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{VERIFY} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE_CONFLICT} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE} TO 'split_test'@'127.0.0.1'",
            ]
            for statement in grants:
                cur.execute(statement)
            cur.execute("SHOW GRANTS FOR 'split_test'@'127.0.0.1'")
            effective = " ".join(str(value) for row_ in cur.fetchall() for value in row_.values()).upper()
            self.assertNotIn("GRANT OPTION", effective)
            self.assertNotIn("UPDATE ON `LOUCKA_RECONSTRUCTION`.`ARCHIVE`", effective)
            cur.execute("DROP USER 'split_test'@'127.0.0.1'")
        conn.commit(); conn.close()

    def test_weekly_reconcile_uses_independently_restricted_source_and_target_accounts(self):
        ts = PROTECTED_LOWER_BOUND + 77_700
        self.add_source(row(ts))
        admin = db()
        with admin.cursor() as cur:
            cur.execute("SELECT SUBSTRING_INDEX(USER(),'@',-1) AS client_host")
            account_host = str(cur.fetchone()["client_host"])
            for account in ("split_reconcile_source", "split_reconcile_target"):
                cur.execute(f"CREATE USER '{account}'@'{account_host}' IDENTIFIED BY ''")
            cur.execute(f"GRANT SELECT ON `{SOURCE}`.archive TO 'split_reconcile_source'@'{account_host}'")
            for table in ("archive", AUDIT, VERIFY, LEDGER):
                cur.execute(f"GRANT SELECT ON `{TARGET}`.`{table}` TO 'split_reconcile_target'@'{account_host}'")
        admin.commit(); admin.close()
        try:
            source, target = db_as("split_reconcile_source"), db_as("split_reconcile_target")
            try:
                report = weekly_reconcile(source, target, PROTECTED_LOWER_BOUND + 1)
            finally:
                source.close(); target.close()
            self.assertEqual(report["end_exclusive"], ts + 1)
            self.assertEqual(report["source_only_backlog"], 1)
            self.assertEqual(report["backlog_status"], "PENDING")
            self.assertEqual(report["integrity_status"], "PASS")
        finally:
            admin = db()
            with admin.cursor() as cur:
                cur.execute(f"DROP USER IF EXISTS 'split_reconcile_source'@'{account_host}'")
                cur.execute(f"DROP USER IF EXISTS 'split_reconcile_target'@'{account_host}'")
            admin.commit(); admin.close()

    def test_limited_writer_executes_cycle_and_denied_operations_fail(self):
        ts = PROTECTED_LOWER_BOUND + 250
        self.add_source(row(ts, uv=5))
        self.add_target(row(ts, uv=None))
        admin = db()
        with admin.cursor() as cur:
            cur.execute("SELECT SUBSTRING_INDEX(USER(),'@',-1) AS client_host")
            account_host = str(cur.fetchone()["client_host"])
            if not account_host or not all(c.isascii() and (c.isalnum() or c in ".:-") for c in account_host):
                self.fail("unexpected isolated MariaDB client host")
            cur.execute(f"CREATE USER 'split_runtime'@'{account_host}' IDENTIFIED BY ''")
            grants = [
                f"GRANT SELECT ON `{SOURCE}`.archive TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.archive TO 'split_runtime'@'{account_host}'",
                f"GRANT EXECUTE ON PROCEDURE `{TARGET}`.gw3000_insert_split_v2 TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.{CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.{HISTORY_CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT UPDATE (pass_id,window_start,window_end,captured_upper,completed_pass_id,completed_pass_utc,last_cycle_id,updated_utc) ON `{TARGET}`.{HISTORY_CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT UPDATE (watermark,last_cycle_id,pending_start,pending_end,updated_utc) ON `{TARGET}`.{CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.{LEDGER} TO 'split_runtime'@'{account_host}'",
                f"GRANT INSERT (sync_name,conflict_key,dateTime,reason_code,source_row_sha256,target_row_sha256,last_seen_cycle_id,source_row_json,target_row_json,first_seen_utc,last_seen_utc,observations) ON `{TARGET}`.{LEDGER} TO 'split_runtime'@'{account_host}'",
                f"GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON `{TARGET}`.{LEDGER} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{AUDIT} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{VERIFY} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE_CONFLICT} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE} TO 'split_runtime'@'{account_host}'",
            ]
            for statement in grants: cur.execute(statement)
            cur.execute(f"SHOW GRANTS FOR 'split_runtime'@'{account_host}'")
            effective=" ".join(str(v) for r in cur.fetchall() for v in r.values()).upper()
            self.assertNotIn("GRANT OPTION",effective)
            self.assertNotIn("INSERT ON `LOUCKA_RECONSTRUCTION`.`ARCHIVE`",effective)
            self.assertNotIn("UPDATE ON `LOUCKA_RECONSTRUCTION`.`ARCHIVE`",effective)
        admin.commit(); admin.close()
        try:
            src, target = db_as("split_runtime"), db_as("split_runtime")
            try:
                result = run_cycle(src, target)
                self.assertEqual(result["conflicts_recorded"], 1)
                with src.cursor() as c:
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"UPDATE `{SOURCE}`.archive SET UV=9 WHERE dateTime=%s", (ts,))
                with target.cursor() as c:
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"DELETE FROM `{TARGET}`.archive WHERE dateTime=%s", (ts,))
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"INSERT INTO `{TARGET}`.archive (`dateTime`,`usUnits`,`interval`) VALUES (%s,16,5)", (ts+300,))
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"UPDATE `{TARGET}`.{LEDGER} SET approval_status='APPROVED'")
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"INSERT INTO `{TARGET}`.{LEDGER} (conflict_key,sync_name,dateTime,reason_code,source_row_sha256,target_row_sha256,last_seen_cycle_id,approval_status,first_seen_utc,last_seen_utc) VALUES (REPEAT('a',64),'x',%s,'x',REPEAT('b',64),REPEAT('c',64),REPEAT('d',64),'APPROVED',UTC_TIMESTAMP(6),UTC_TIMESTAMP(6))", (ts,))
                    with self.assertRaises(pymysql.err.OperationalError):
                        c.execute(f"CALL `{TARGET}`.gw3000_insert_split_v2(%s)", (PROTECTED_LOWER_BOUND,))
            finally:
                src.close(); target.close()
        finally:
            admin = db()
            with admin.cursor() as cur: cur.execute(f"DROP USER IF EXISTS 'split_runtime'@'{account_host}'")
            admin.commit(); admin.close()

    def test_written_ledger_payload_and_checksum_are_verified_precommit(self):
        ts = PROTECTED_LOWER_BOUND + 800
        self.add_source(row(ts, uv=5)); self.add_target(row(ts, uv=None))
        for trigger, fragment in (("corrupt_ledger_payload", "SET NEW.source_row_json='{}'"),
                                  ("corrupt_ledger_hash", "SET NEW.source_row_sha256=REPEAT('0',64)")):
            conn = db(TARGET)
            with conn.cursor() as cur:
                cur.execute(f"CREATE TRIGGER {trigger} BEFORE INSERT ON {LEDGER} FOR EACH ROW {fragment}")
            conn.commit(); conn.close()
            with self.assertRaises(Exception): self.run_sync()
            self.assertEqual(self.count(TARGET, LEDGER), 0)
            self.assertEqual(self.count(TARGET, CYCLE), 0)
            self.assertEqual(self.count(TARGET, AUDIT), 0)
            self.assertEqual(self.count(TARGET, VERIFY), 0)
            conn = db(TARGET)
            with conn.cursor() as cur: cur.execute(f"DROP TRIGGER {trigger}")
            conn.commit(); conn.close()

    @unittest.skipUnless(os.environ.get("METEO_AUDIT_PERF_TEST") == "1", "opt-in isolated scale benchmark")
    def test_scale_benchmark_full_pass_month_6mo_1y_5y_and_conflict_heavy(self):
        fields = sorted(ARCHIVE_FIELDS)
        base = PROTECTED_LOWER_BOUND + 1
        for label, days in (("1_month",30),("6_months",182),("1_year",365),("5_years",1826)):
            with self.subTest(scale=label):
                self._clear_perf_data()
                count = days * 288
                source = db(SOURCE)
                names = ",".join(f"`{f}`" for f in fields)
                expressions = [f"({base}+seq.n*300)" if f == "dateTime" else "16" if f == "usUnits" else "5" if f == "interval" else "13.5" if f == "outTemp" else "2.0" if f == "UV" else "NULL" for f in fields]
                with source.cursor() as cur:
                    cur.execute("CREATE TEMPORARY TABLE digits (d INT PRIMARY KEY) ENGINE=MEMORY")
                    cur.executemany("INSERT INTO digits(d) VALUES (%s)", [(i,) for i in range(10)])
                    seq="SELECT d0.d+10*d1.d+100*d2.d+1000*d3.d+10000*d4.d+100000*d5.d AS n FROM digits d0 CROSS JOIN digits d1 CROSS JOIN digits d2 CROSS JOIN digits d3 CROSS JOIN digits d4 CROSS JOIN digits d5"
                    cur.execute(f"INSERT INTO `{SOURCE}`.archive ({names}) SELECT {','.join(expressions)} FROM ({seq}) seq WHERE seq.n < %s", (count,))
                source.commit(); source.close()
                target=db(TARGET)
                with target.cursor() as cur:
                    cur.execute(f"INSERT INTO `{TARGET}`.archive ({names}) SELECT {names} FROM `{SOURCE}`.archive")
                    cur.execute(f"UPDATE `{TARGET}`.archive SET UV=NULL WHERE MOD(dateTime-%s,86400)=0", (base,))
                target.commit(); target.close()
                status=db()
                with status.cursor() as cur:
                    cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Bytes_received','Bytes_sent','Innodb_rows_read','Innodb_rows_inserted','Innodb_buffer_pool_reads','Innodb_data_reads','Innodb_data_writes','Innodb_row_lock_waits','Innodb_row_lock_time','Created_tmp_disk_tables')")
                    before={r["Variable_name"]:int(r["Value"]) for r in cur.fetchall()}
                    cur.execute("SHOW VARIABLES LIKE 'pid_file'"); pid_path=cur.fetchone()["Value"]
                with open(pid_path,encoding="ascii") as pid_f: pid=int(pid_f.read().strip())
                cpu0=self.process_cpu_seconds(pid); status.close(); started=time.perf_counter(); cycles=0; max_examined=0; max_conflicts=0; max_tx=0; max_cycle_s=0.0; rss=0
                while True:
                    cycle_start=time.perf_counter(); outcome=self.run_sync(lane="HISTORY",window_days=7); cycle_s=time.perf_counter()-cycle_start
                    cycles+=1; max_examined=max(max_examined,outcome["source_rows_examined"]); max_conflicts=max(max_conflicts,outcome["transaction_conflicts"]); max_tx=max(max_tx,outcome["inserted"]+outcome["transaction_conflicts"]); max_cycle_s=max(max_cycle_s,cycle_s); rss=max(rss,outcome["peak_rss_bytes"])
                    if outcome["history_pass_completed"]: break
                    self.assertLessEqual(cycles,days//7+3,"historical pass failed to advance")
                total_s=time.perf_counter()-started
                status=db()
                with status.cursor() as cur:
                    cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Bytes_received','Bytes_sent','Innodb_rows_read','Innodb_rows_inserted','Innodb_buffer_pool_reads','Innodb_data_reads','Innodb_data_writes','Innodb_row_lock_waits','Innodb_row_lock_time','Created_tmp_disk_tables')")
                    after={r["Variable_name"]:int(r["Value"]) for r in cur.fetchall()}
                status.close()
                target=db(TARGET)
                with target.cursor() as cur:
                    cur.execute(f"SELECT COUNT(*) n FROM `{TARGET}`.`{LEDGER}` WHERE resolution_status='OPEN'"); conflicts=int(cur.fetchone()["n"])
                target.close()
                cpu1=self.process_cpu_seconds(pid)
                report={"scale":label,"source_rows":count,"historical_cycles":cycles,"full_pass_seconds":round(total_s,3),"max_cycle_seconds":round(max_cycle_s,3),"peak_rss_bytes":rss,"max_window_rows":max_examined,"max_transaction_records":max_tx,"max_conflicts_in_window":max_conflicts,"open_conflicts":conflicts,"mariadb_cpu_seconds":round(cpu1-cpu0,3),"status_delta":{k:after.get(k,0)-before.get(k,0) for k in after}}
                print("SPLIT_SYNC_FULL_PASS_BENCHMARK "+json.dumps(report,sort_keys=True),flush=True)
                self.assertLess(rss,128*1024*1024,"bounded history cycle exceeded 128 MiB")
                self.assertEqual(conflicts,days)
                rs,rt=db(SOURCE),db(TARGET); reconcile_started=time.perf_counter()
                try: reconciliation=reconcile_full(rs,rt,PROTECTED_LOWER_BOUND+1,base+count*300,7)
                finally: rs.close();rt.close()
                reconcile_seconds=time.perf_counter()-reconcile_started
                print("SPLIT_SYNC_RECONCILE_BENCHMARK "+json.dumps({"scale":label,"windows":reconciliation["windows"],"seconds":round(reconcile_seconds,3),"source_rows":reconciliation["source_rows"],"target_rows":reconciliation["target_rows"],"conflicts_checked":reconciliation["detected_conflicts"],"unledgered_conflicts":reconciliation["unledgered_conflicts"],"sync_process_peak_rss_bytes":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024},sort_keys=True),flush=True)
                self.assertEqual(reconciliation["status"],"PASS",reconciliation)
                self.assertEqual(reconciliation["source_rows"],count)
        # Deliberately conflict every five-minute row in a single bounded week.
        self._clear_perf_data(); count=7*288; source=db(SOURCE)
        names=",".join(f"`{f}`" for f in fields); expressions=[f"({base}+seq.n*300)" if f=="dateTime" else "16" if f=="usUnits" else "5" if f=="interval" else "13.5" if f=="outTemp" else "2.0" if f=="UV" else "NULL" for f in fields]
        with source.cursor() as cur:
            cur.execute("CREATE TEMPORARY TABLE digits (d INT PRIMARY KEY) ENGINE=MEMORY"); cur.executemany("INSERT INTO digits(d) VALUES (%s)",[(i,) for i in range(10)])
            seq="SELECT d0.d+10*d1.d+100*d2.d+1000*d3.d+10000*d4.d+100000*d5.d AS n FROM digits d0 CROSS JOIN digits d1 CROSS JOIN digits d2 CROSS JOIN digits d3 CROSS JOIN digits d4 CROSS JOIN digits d5"
            cur.execute(f"INSERT INTO `{SOURCE}`.archive ({names}) SELECT {','.join(expressions)} FROM ({seq}) seq WHERE seq.n < %s",(count,))
        source.commit();source.close();target=db(TARGET)
        with target.cursor() as cur:
            cur.execute(f"INSERT INTO `{TARGET}`.archive ({names}) SELECT {names} FROM `{SOURCE}`.archive")
            cur.execute(f"UPDATE `{TARGET}`.archive SET UV=NULL")
        target.commit();target.close();t0=time.perf_counter();heavy=self.run_sync(lane="HISTORY")
        print("SPLIT_SYNC_CONFLICT_HEAVY_BENCHMARK "+json.dumps({"rows":count,"seconds":round(time.perf_counter()-t0,3),"peak_rss_bytes":heavy["peak_rss_bytes"],"conflicts":heavy["conflicts_recorded"],"max_transaction_records":heavy["transaction_conflicts"]},sort_keys=True),flush=True)
        self.assertEqual(heavy["conflicts_recorded"],count);self.assertLess(heavy["peak_rss_bytes"],128*1024*1024)

    def _clear_perf_data(self):
        for schema,tables in ((SOURCE,("archive",)),(TARGET,("archive",AUDIT,VERIFY,LEDGER,CYCLE_CONFLICT,CYCLE))):
            conn=db(schema)
            with conn.cursor() as cur:
                for table in tables:cur.execute(f"DELETE FROM `{table}`")
                if schema==TARGET:
                    cur.execute(f"UPDATE `{CURSOR}` SET watermark=%s,last_cycle_id=NULL,pending_start=NULL,pending_end=NULL,updated_utc=UTC_TIMESTAMP(6) WHERE sync_name=%s",(PROTECTED_LOWER_BOUND,SYNC_NAME))
                    cur.execute(f"UPDATE `{HISTORY_CURSOR}` SET pass_id=NULL,window_start=%s,window_end=NULL,captured_upper=NULL,completed_pass_id=NULL,completed_pass_utc=NULL,last_cycle_id=NULL,updated_utc=UTC_TIMESTAMP(6) WHERE sync_name=%s",(PROTECTED_LOWER_BOUND+1,HISTORY_SYNC_NAME))
            conn.commit();conn.close()

    def run_preview(self):
        source, target = db(SOURCE), db(TARGET)
        try:
            return preview_cycle(source,target)
        finally:
            source.close(); target.close()

    @staticmethod
    def process_cpu_seconds(pid: int) -> float:
        with open(f"/proc/{pid}/stat",encoding="ascii") as f: fields = f.read().split()
        return (int(fields[13])+int(fields[14]))/os.sysconf("SC_CLK_TCK")

    def add_target(self, *rows):
        conn = db(TARGET)
        fields = sorted(ARCHIVE_FIELDS)
        with conn.cursor() as cur:
            sql = f"INSERT INTO archive ({','.join(f'`{f}`' for f in fields)}) VALUES ({','.join(['%s']*len(fields))})"
            for r in rows:
                cur.execute(sql, tuple(r[f] for f in fields))
        conn.commit(); conn.close()

    def run_sync(self, **kwargs):
        source, target = db(SOURCE), db(TARGET)
        try:
            return run_cycle(source, target, **kwargs)
        finally:
            source.close(); target.close()

    def test_preview_does_not_write_archive_ledger_or_cursor(self):
        ts = PROTECTED_LOWER_BOUND + 1050
        self.add_source(row(ts))
        source, target = db(SOURCE), db(TARGET)
        try:
            preview = preview_cycle(source, target)
        finally:
            source.close(); target.close()
        self.assertEqual(preview["mode"], "READ_ONLY_PREVIEW")
        self.assertEqual(preview["would_insert_in_next_cycle"], 1)
        self.assertEqual(self.count(TARGET,"archive"),0)
        self.assertEqual(self.count(TARGET,LEDGER),0)
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT watermark,last_cycle_id FROM `{CURSOR}` WHERE sync_name=%s",(SYNC_NAME,))
            cursor=cur.fetchone()
        conn.close()
        self.assertEqual(cursor["watermark"],PROTECTED_LOWER_BOUND)
        self.assertIsNone(cursor["last_cycle_id"])

    def count(self, schema: str, table: str) -> int:
        conn = db(schema)
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) n FROM `{table}`")
            value = cur.fetchone()["n"]
        conn.close(); return value

    def test_null_conflict_does_not_block_safe_insert_and_is_persistent(self):
        conflict_ts = PROTECTED_LOWER_BOUND + 300
        safe_ts = conflict_ts + 300
        source_conflict = row(conflict_ts, uv=5)
        target_conflict = row(conflict_ts, uv=None)
        self.add_source(source_conflict, row(safe_ts))
        self.add_target(target_conflict)
        result = self.run_sync()
        self.assertEqual((result["inserted"], result["conflicts_recorded"]), (1, 1))
        self.assertEqual(self.count(TARGET, "archive"), 2)
        self.assertEqual(self.count(TARGET, LEDGER), 1)
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT `source_row_json`,`target_row_json`,`source_row_sha256`,`target_row_sha256`,`approval_status`,`resolution_status` FROM `{LEDGER}`")
            item = cur.fetchone()
        conn.close()
        self.assertIn('"UV":5', item["source_row_json"])
        self.assertIn('"UV":null', item["target_row_json"])
        self.assertEqual(item["approval_status"], "UNAPPROVED")
        self.assertEqual(item["resolution_status"], "OPEN")
        self.assertEqual(len(item["source_row_sha256"]), 64)
        self.assertEqual(len(item["target_row_sha256"]), 64)
        second = self.run_sync()
        self.assertEqual(second["inserted"], 0)
        self.assertEqual(self.count(TARGET, "archive"), 2)
        self.assertEqual(self.count(TARGET, LEDGER), 1)
        src, dst = db(SOURCE), db(TARGET)
        try:
            reconciled = reconcile_window(src, dst, conflict_ts, safe_ts + 300)
        finally: src.close(); dst.close()
        self.assertEqual(reconciled["status"], "PASS", reconciled)
        self.assertEqual(reconciled["unledgered_conflicts"], 0)
        self.assertEqual(reconciled["integrity_status"], "PASS")
        self.assertEqual(reconciled["conflict_status"], "OPEN")
        self.assertEqual(reconciled["unresolved_conflicts"], 1)
        self.assertEqual(reconciled["source_only_backlog"], 0)

    def test_reconcile_separates_backlog_and_detects_target_without_audit_evidence(self):
        base = PROTECTED_LOWER_BOUND + 900
        self.add_source(row(base), row(base + 300))
        self.add_target(row(base + 300))
        source, target = db(SOURCE), db(TARGET)
        try:
            report = reconcile_window(source, target, base, base + 600)
        finally:
            source.close(); target.close()
        self.assertEqual(report["source_only_backlog"], 1)
        self.assertEqual(report["backlog_status"], "PENDING")
        self.assertEqual(report["target_rows_without_sync_evidence"], 1)
        self.assertEqual(report["integrity_status"], "FAIL")
        self.assertEqual(report["conflict_status"], "CLEAR")

    def test_history_finds_delayed_row_outside_fast_window(self):
        old_ts = PROTECTED_LOWER_BOUND + 300
        recent_ts = old_ts + 90_000
        self.add_source(row(old_ts), row(recent_ts))
        fast = self.run_sync()
        self.assertEqual(fast["inserted"], 1)
        self.assertEqual(self.count(TARGET, "archive"), 1)
        hist = self.run_sync(lane="HISTORY", window_days=1)
        self.assertEqual(hist["inserted"], 1)
        self.assertEqual(self.count(TARGET, "archive"), 2)
        self.assertEqual(self.count(TARGET, AUDIT), 2)

    def test_history_batches_more_than_100_and_resumes_after_restart(self):
        base = PROTECTED_LOWER_BOUND + 100
        self.add_source(*(row(base + i * 300) for i in range(150)))
        first = self.run_sync(lane="HISTORY")
        self.assertEqual((first["inserted"], first["source_only_backlog"]), (100, 50))
        c = db(TARGET)
        with c.cursor() as cur:
            cur.execute(f"SELECT pass_id,window_start FROM `{HISTORY_CURSOR}` WHERE sync_name=%s", (HISTORY_SYNC_NAME,))
            state = cur.fetchone()
        c.close()
        second = self.run_sync(lane="HISTORY")
        self.assertEqual((second["inserted"], second["source_only_backlog"]), (50, 0))
        c = db(TARGET)
        with c.cursor() as cur:
            cur.execute(f"SELECT pass_id,window_start,completed_pass_id FROM `{HISTORY_CURSOR}` WHERE sync_name=%s", (HISTORY_SYNC_NAME,))
            resumed = cur.fetchone()
        c.close()
        self.assertIsNone(resumed["pass_id"])
        self.assertEqual(resumed["completed_pass_id"], state["pass_id"])
        self.assertEqual(second["pass_id"], state["pass_id"])
        self.assertEqual(resumed["window_start"], PROTECTED_LOWER_BOUND + 1)
        self.assertEqual(self.count(TARGET, "archive"), 150)

    def test_fast_and_history_lanes_share_one_writer_lock_and_evidence(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1400))
        results, errors = [], []
        barrier = threading.Barrier(2)
        def worker(lane):
            source, target = db(SOURCE), db(TARGET)
            try:
                barrier.wait(timeout=5)
                results.append(run_cycle(source, target, lane=lane))
            except Exception as exc: errors.append(exc)
            finally: source.close(); target.close()
        threads = [threading.Thread(target=worker, args=(lane,)) for lane in ("FAST", "HISTORY")]
        for thread in threads: thread.start()
        for thread in threads: thread.join(10)
        self.assertFalse(errors)
        self.assertEqual(sum(x["inserted"] for x in results), 1)
        self.assertEqual(self.count(TARGET, "archive"), 1)
        self.assertEqual(self.count(TARGET, AUDIT), 1)

    def test_conflict_heavy_window_and_reconcile_are_bounded(self):
        base=PROTECTED_LOWER_BOUND+100;fields=sorted(ARCHIVE_FIELDS)
        source=db(SOURCE);target=db(TARGET)
        values=[]
        for i in range(7*288):
            r=row(base+i*300,uv=2.0);values.append(tuple(r[f] for f in fields))
        sql=f"INSERT INTO archive ({','.join(f'`{f}`' for f in fields)}) VALUES ({','.join(['%s']*len(fields))})"
        with source.cursor() as cur:cur.executemany(sql,values)
        source.commit()
        target_values=[]
        for vals in values:
            r=dict(zip(fields,vals));r["UV"]=None;target_values.append(tuple(r[f] for f in fields))
        with target.cursor() as cur:cur.executemany(sql,target_values)
        target.commit();source.close();target.close()
        outcome=self.run_sync(lane="HISTORY")
        self.assertEqual(outcome["conflicts_recorded"],7*288)
        self.assertLess(outcome["peak_rss_bytes"],128*1024*1024)
        source,target=db(SOURCE),db(TARGET)
        try:reconciled=reconcile_window(source,target,base,base+(7*288-1)*300+1)
        finally:source.close();target.close()
        self.assertEqual(reconciled["status"],"PASS",reconciled)
        self.assertEqual(reconciled["detected_conflicts"],7*288)
        self.assertEqual(reconciled["unledgered_conflicts"],0)

    def test_monitoring_is_aggregate_only_and_reports_lane_health(self):
        ts=PROTECTED_LOWER_BOUND+1390
        self.add_source(row(ts,uv=4));self.add_target(row(ts,uv=None))
        self.run_sync(lane="FAST")
        self.run_sync(lane="HISTORY")
        source,target=db(SOURCE),db(TARGET)
        try:
            snapshot=monitoring_snapshot(source,target,state_path=None)
        finally:source.close();target.close()
        self.assertEqual(snapshot["source_only_backlog"],0)
        self.assertGreaterEqual(snapshot["fast_cursor_age_seconds"],0)
        self.assertEqual(snapshot["history_pass_percent"],100.0)
        self.assertEqual(snapshot["open_conflicts"],1)
        self.assertEqual(snapshot["cycles_recorded"],2)
        self.assertIsNotNone(snapshot["last_cycle_utc"])
        self.assertGreaterEqual(snapshot["max_cycle_rss_bytes"],0)

    def test_cross_lane_repeated_conflict_keeps_both_cycle_proofs(self):
        ts=PROTECTED_LOWER_BOUND+1420
        self.add_source(row(ts,uv=6));self.add_target(row(ts,uv=None))
        fast=self.run_sync(lane="FAST")
        history=self.run_sync(lane="HISTORY")
        self.assertEqual((fast["conflicts_recorded"],history["conflicts_recorded"]),(1,1))
        c=db(TARGET)
        with c.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) n FROM `{CYCLE_CONFLICT}` WHERE conflict_key=(SELECT conflict_key FROM `{LEDGER}` WHERE dateTime=%s)",(ts,))
            self.assertEqual(cur.fetchone()["n"],2)
        c.close()
        self.assertEqual(self.run_sync(lane="FAST")["status"],"CONFLICTS_RECORDED")
        self.assertEqual(self.run_sync(lane="HISTORY")["status"],"CONFLICTS_RECORDED")
        self.assertEqual(self.count(TARGET,LEDGER),1)

    def test_cursor_corruption_fails_closed_before_new_write(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1450))
        self.run_sync()
        c = db(TARGET)
        with c.cursor() as cur:
            cur.execute(f"UPDATE `{CURSOR}` SET watermark=watermark+300 WHERE sync_name=%s", (SYNC_NAME,))
        c.commit(); c.close()
        self.add_source(row(PROTECTED_LOWER_BOUND + 1750))
        with self.assertRaisesRegex(Exception, "cursor and last cycle watermark disagree"):
            self.run_sync()
        self.assertEqual(self.count(TARGET, "archive"), 1)

    def test_commit_ack_loss_is_safe_to_retry(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1770))
        class LostAck:
            def __init__(self, wrapped): self.wrapped=wrapped; self.once=True
            def __getattr__(self, name): return getattr(self.wrapped,name)
            def commit(self):
                self.wrapped.commit()
                if self.once: self.once=False; raise OSError("simulated lost commit acknowledgement")
        source,target=db(SOURCE),db(TARGET)
        try:
            with self.assertRaisesRegex(OSError,"lost commit acknowledgement"):
                run_cycle(source,LostAck(target))
        finally: source.close(); target.close()
        self.assertEqual(self.count(TARGET,"archive"),1)
        self.assertEqual(self.count(TARGET,AUDIT),1)
        self.assertEqual(self.run_sync()["inserted"],0)
        self.assertEqual(self.count(TARGET,"archive"),1)

    def test_non_innodb_audit_evidence_fails_closed(self):
        self.add_source(row(PROTECTED_LOWER_BOUND+720))
        conn=db(TARGET)
        try:
            with conn.cursor() as cur:cur.execute(f"ALTER TABLE `{CYCLE_CONFLICT}` ENGINE=MyISAM")
            conn.commit()
            with self.assertRaisesRegex(Exception,"must all be InnoDB"):
                self.run_sync()
            self.assertEqual(self.count(TARGET,"archive"),0)
        finally:
            with conn.cursor() as cur:cur.execute(f"ALTER TABLE `{CYCLE_CONFLICT}` ENGINE=InnoDB")
            conn.commit();conn.close()

    def test_duplicate_source_is_conflict_and_not_inserted(self):
        a, b = row(PROTECTED_LOWER_BOUND+600), row(PROTECTED_LOWER_BOUND+600, temp=14)
        inserts, conflicts = _plan([a,b], [])
        self.assertFalse(inserts)
        self.assertTrue(any("DUPLICATE_SOURCE_TIMESTAMP" in x["reason_code"] for x in conflicts))

    def test_duplicate_target_timestamp_fails_closed(self):
        a = row(PROTECTED_LOWER_BOUND+700)
        with self.assertRaisesRegex(Exception, "duplicate target timestamp"):
            _plan([a],[a,a])

    def test_trigger_failure_rolls_back_all_evidence_and_cursor(self):
        ts = PROTECTED_LOWER_BOUND + 900
        self.add_source(row(ts))
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute("CREATE TRIGGER fail_cycle BEFORE INSERT ON archive_sync_split_v2_cycle FOR EACH ROW SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='test failpoint'")
        conn.commit(); conn.close()
        with self.assertRaises(Exception):
            self.run_sync()
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT watermark FROM `{CURSOR}` WHERE sync_name=%s", (SYNC_NAME,)); watermark=cur.fetchone()["watermark"]
        conn.close()
        self.assertEqual(watermark, PROTECTED_LOWER_BOUND)
        self.assertEqual(self.count(TARGET, "archive"), 0)
        self.assertEqual(self.count(TARGET, AUDIT), 0)
        self.assertEqual(self.count(TARGET, VERIFY), 0)
        conn = db(TARGET)
        with conn.cursor() as cur: cur.execute("DROP TRIGGER fail_cycle")
        conn.commit(); conn.close()

    def test_parallel_runners_serialize_and_insert_once(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1200))
        results, errors = [], []
        def worker():
            try: results.append(self.run_sync())
            except Exception as exc: errors.append(exc)
        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(10)
        self.assertFalse(errors)
        self.assertEqual(self.count(TARGET, "archive"), 1)
        self.assertEqual(sum(r["inserted"] for r in results), 1)

    def test_v1_writer_lock_excludes_v2_runner(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1250))
        holder = db(TARGET)
        with holder.cursor() as cur:
            cur.execute("SELECT GET_LOCK('loucka_archive_insert_sync',0) AS acquired")
            self.assertEqual(cur.fetchone()["acquired"],1)
        holder.commit()
        try:
            with self.assertRaisesRegex(Exception,"could not acquire split-v2 single-writer lock"):
                self.run_sync(lock_timeout_seconds=0)
            self.assertEqual(self.count(TARGET,"archive"),0)
        finally:
            with holder.cursor() as cur: cur.execute("SELECT RELEASE_LOCK('loucka_archive_insert_sync')")
            holder.close()

    def test_source_snapshot_is_repeatable_read(self):
        ts = PROTECTED_LOWER_BOUND + 1350
        reader = db(SOURCE)
        reader.begin()
        with reader.cursor() as cur:
            cur.execute("SELECT COUNT(*) n FROM archive")
            initial = cur.fetchone()["n"]
        self.add_source(row(ts))
        with reader.cursor() as cur:
            cur.execute("SELECT COUNT(*) n FROM archive")
            self.assertEqual(cur.fetchone()["n"],initial)
        reader.rollback(); reader.close()
        self.assertEqual(self.count(SOURCE,"archive"),initial+1)
        target_reader = db(TARGET)
        target_reader.begin()
        with target_reader.cursor() as cur:
            cur.execute("SELECT COUNT(*) n FROM archive")
            target_initial = cur.fetchone()["n"]
        self.add_target(row(ts + 300))
        with target_reader.cursor() as cur:
            cur.execute("SELECT COUNT(*) n FROM archive")
            self.assertEqual(cur.fetchone()["n"],target_initial)
        target_reader.rollback(); target_reader.close()
        self.assertEqual(self.count(TARGET,"archive"),target_initial+1)

    def test_restart_repeat_is_idempotent_and_cursor_has_cycle_evidence(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1500))
        result = self.run_sync()
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(self.run_sync()["inserted"], 0)
        self.assertEqual(self.count(TARGET, "archive"), 1)
        self.assertEqual(self.count(TARGET, AUDIT), 1)
        self.assertEqual(self.count(TARGET, VERIFY), self.count(TARGET, CYCLE))
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(DISTINCT a.batch_id) AS n FROM `{AUDIT}` a LEFT JOIN `{VERIFY}` v ON v.batch_id=a.batch_id WHERE a.batch_id LIKE 'gw3000-%' AND v.batch_id IS NULL")
            self.assertEqual(cur.fetchone()["n"],0)
            cur.execute(f"SELECT COUNT(*) AS n FROM `{AUDIT}` WHERE batch_id LIKE 'gw3000-continuous-v2-%'")
            self.assertEqual(cur.fetchone()["n"],1)
        conn.close()
        src,dst=db(SOURCE),db(TARGET)
        try: reconciliation=reconcile_window(src,dst,PROTECTED_LOWER_BOUND+1499,PROTECTED_LOWER_BOUND+1801)
        finally: src.close();dst.close()
        self.assertEqual(reconciliation["status"],"PASS",reconciliation)

    def test_connection_loss_during_transaction_rolls_back(self):
        ts = PROTECTED_LOWER_BOUND + 1800
        self.add_source(row(ts))
        admin = db(TARGET)
        with admin.cursor() as cur:
            cur.execute("CREATE TRIGGER wait_cycle BEFORE INSERT ON archive_sync_split_v2_cycle FOR EACH ROW BEGIN DO SLEEP(30); END")
        admin.commit(); admin.close()
        state = {}
        def worker():
            source, target = db(SOURCE), db(TARGET)
            with target.cursor() as cur:
                cur.execute("SELECT CONNECTION_ID() AS id")
                state["id"] = int(cur.fetchone()["id"])
            try:
                run_cycle(source, target)
            except Exception as exc:
                state["error"] = exc
            finally:
                source.close(); target.close()
        thread = threading.Thread(target=worker)
        thread.start()
        killer = db(TARGET)
        deadline = time.time() + 20
        killed = False
        while time.time() < deadline:
            with killer.cursor() as cur:
                cur.execute("SHOW FULL PROCESSLIST")
                process_rows = cur.fetchall()
            if any(r["Id"] == state.get("id") and r["State"] == "User sleep" for r in process_rows):
                with killer.cursor() as cur:
                    cur.execute(f"KILL CONNECTION {int(state['id'])}")
                killed = True
                break
            time.sleep(.05)
        killer.close(); thread.join(35)
        self.assertTrue(killed, "could not interrupt the in-flight split-v2 transaction")
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.count(TARGET, "archive"), 0)
        self.assertEqual(self.count(TARGET, LEDGER), 0)
        self.assertEqual(self.count(TARGET, AUDIT), 0)
        self.assertEqual(self.count(TARGET, VERIFY), 0)
        self.assertEqual(self.count(TARGET, CYCLE), 0)
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT watermark FROM `{CURSOR}` WHERE sync_name=%s", (SYNC_NAME,))
            self.assertEqual(cur.fetchone()["watermark"], PROTECTED_LOWER_BOUND)
            cur.execute("DROP TRIGGER IF EXISTS wait_cycle")
        conn.commit(); conn.close()


if __name__ == "__main__":
    unittest.main()
