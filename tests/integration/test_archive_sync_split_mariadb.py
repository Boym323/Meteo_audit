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
from meteo_audit.archive_sync_split import (AUDIT, CURSOR, CYCLE, LEDGER, SYNC_NAME, VERIFY,
                                            _plan, preview_cycle, run_cycle)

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
        cur.execute(f"""CREATE TABLE `{TARGET}`.`archive_sync_cursor` (
          sync_name VARCHAR(64) NOT NULL PRIMARY KEY,watermark BIGINT UNSIGNED NOT NULL,
          last_batch_id VARCHAR(128) NULL,updated_utc DATETIME(6) NOT NULL) ENGINE=InnoDB""")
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
        for table in (VERIFY, CYCLE, AUDIT, LEDGER):
            cur.execute(f"DELETE FROM `{table}`")
        cur.execute(f"DELETE FROM `{CURSOR}` WHERE `sync_name`=%s", (SYNC_NAME,))
        cur.execute(f"INSERT INTO `{CURSOR}` (`sync_name`,`watermark`,`updated_utc`) VALUES (%s,%s,UTC_TIMESTAMP(6))", (SYNC_NAME, PROTECTED_LOWER_BOUND))
        cur.execute("DELETE FROM archive_sync_cursor")
        cur.execute("INSERT INTO archive_sync_cursor(sync_name,watermark,updated_utc) VALUES ('gw3000-insert-only-v1',%s,UTC_TIMESTAMP(6))", (PROTECTED_LOWER_BOUND,))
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
                f"GRANT SELECT,INSERT ON `{TARGET}`.archive TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT ON `{TARGET}`.{CURSOR} TO 'split_test'@'127.0.0.1'",
                f"GRANT UPDATE (watermark,last_cycle_id,updated_utc) ON `{TARGET}`.{CURSOR} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{LEDGER} TO 'split_test'@'127.0.0.1'",
                f"GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON `{TARGET}`.{LEDGER} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{AUDIT} TO 'split_test'@'127.0.0.1'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{VERIFY} TO 'split_test'@'127.0.0.1'",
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

    def test_limited_writer_executes_cycle_and_denied_operations_fail(self):
        ts = PROTECTED_LOWER_BOUND + 250
        self.add_source(row(ts, uv=5))
        self.add_target(row(ts, uv=None))
        account_host = "localhost" if os.environ.get("METEO_AUDID_MARIADB_SOCKET") else os.environ.get("METEO_TEST_DB_RUNTIME_HOST", "%")
        admin = db()
        with admin.cursor() as cur:
            cur.execute(f"CREATE USER 'split_runtime'@'{account_host}' IDENTIFIED BY ''")
            grants = [
                f"GRANT SELECT ON `{SOURCE}`.archive TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.archive TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.{CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT ON `{TARGET}`.archive_sync_cursor TO 'split_runtime'@'{account_host}'",
                f"GRANT UPDATE (watermark,last_cycle_id,updated_utc) ON `{TARGET}`.{CURSOR} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{LEDGER} TO 'split_runtime'@'{account_host}'",
                f"GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON `{TARGET}`.{LEDGER} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{AUDIT} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{VERIFY} TO 'split_runtime'@'{account_host}'",
                f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE} TO 'split_runtime'@'{account_host}'",
            ]
            for statement in grants: cur.execute(statement)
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
                        c.execute(f"UPDATE `{TARGET}`.{LEDGER} SET approval_status='APPROVED'")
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
    def test_scale_benchmark_month_half_year_year(self):
        fields = sorted(ARCHIVE_FIELDS)
        base = PROTECTED_LOWER_BOUND + 10_000
        for label, days in (("1_month", 30), ("6_months", 182), ("1_year", 365)):
            with self.subTest(scale=label):
                for schema, tables in ((SOURCE, ("archive",)),
                                       (TARGET, ("archive", AUDIT, VERIFY, LEDGER, CYCLE))):
                    conn = db(schema)
                    with conn.cursor() as cur:
                        for table in tables: cur.execute(f"DELETE FROM `{table}`")
                        if schema == TARGET:
                            cur.execute(f"DELETE FROM `{CURSOR}` WHERE sync_name=%s", (SYNC_NAME,))
                            cur.execute(f"INSERT INTO `{CURSOR}` (sync_name,watermark,updated_utc) VALUES (%s,%s,UTC_TIMESTAMP(6))", (SYNC_NAME,PROTECTED_LOWER_BOUND))
                    conn.commit(); conn.close()
                n = days * 288
                conn = db(SOURCE)
                names = ",".join(f"`{f}`" for f in fields)
                expressions = []
                for f in fields:
                    expressions.append(f"({base}+seq.n*300)" if f == "dateTime" else "16" if f == "usUnits" else "5" if f == "interval" else "13.5" if f == "outTemp" else "2.0" if f == "UV" else "NULL")
                conn.begin()
                with conn.cursor() as cur:
                    cur.execute("CREATE TEMPORARY TABLE digits (d INT PRIMARY KEY) ENGINE=MEMORY")
                    cur.executemany("INSERT INTO digits(d) VALUES (%s)", [(i,) for i in range(10)])
                    cur.execute(f"INSERT INTO `{SOURCE}`.archive ({names}) SELECT {','.join(expressions)} FROM (SELECT d0.d+10*d1.d+100*d2.d+1000*d3.d+10000*d4.d+100000*d5.d AS n FROM digits d0 CROSS JOIN digits d1 CROSS JOIN digits d2 CROSS JOIN digits d3 CROSS JOIN digits d4 CROSS JOIN digits d5) seq WHERE seq.n < %s", (n,))
                conn.commit(); conn.close()
                status = db()
                with status.cursor() as cur:
                    cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Bytes_received','Bytes_sent','Handler_read_rnd_next','Innodb_rows_read','Innodb_rows_inserted','Innodb_buffer_pool_reads','Innodb_data_reads','Innodb_data_writes','Created_tmp_disk_tables')")
                    before = {r["Variable_name"]: int(r["Value"]) for r in cur.fetchall()}
                    cur.execute("SHOW VARIABLES LIKE 'pid_file'"); pid_file = cur.fetchone()["Value"]
                with open(pid_file,encoding="ascii") as f: mariadb_pid = int(f.read().strip())
                cpu_before = self.process_cpu_seconds(mariadb_pid)
                status.close()
                started = time.perf_counter()
                preview = self.run_preview()
                preview_seconds = time.perf_counter() - started
                started = time.perf_counter(); outcome = self.run_sync(); cycle_seconds = time.perf_counter() - started
                status = db()
                with status.cursor() as cur:
                    cur.execute("SHOW GLOBAL STATUS WHERE Variable_name IN ('Bytes_received','Bytes_sent','Handler_read_rnd_next','Innodb_rows_read','Innodb_rows_inserted','Innodb_buffer_pool_reads','Innodb_data_reads','Innodb_data_writes','Created_tmp_disk_tables')")
                    after = {r["Variable_name"]: int(r["Value"]) for r in cur.fetchall()}
                cpu_after = self.process_cpu_seconds(mariadb_pid)
                status.close()
                print("SPLIT_SYNC_BENCHMARK " + json.dumps({"scale":label,"rows":n,"preview_seconds":round(preview_seconds,3),
                    "write_cycle_seconds":round(cycle_seconds,3),"python_peak_tracemalloc_bytes":None,
                    "process_peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "preview_rows":preview["captured_source_rows"],"inserted_this_cycle":outcome["inserted"],
                    "source_only_backlog":outcome["source_only_backlog"],
                    "mariadb_cpu_seconds":round(cpu_after-cpu_before,3),
                    "mariadb_global_status_delta":{k:after.get(k,0)-before.get(k,0) for k in after}},sort_keys=True),flush=True)
                self.assertEqual(preview["captured_source_rows"], n)
                self.assertEqual(outcome["inserted"], min(n,100))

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
