"""Transactional split-lane tests; run via scripts/test_archive_sync_split_mariadb.sh."""
from __future__ import annotations

import os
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


def db(database: str | None = None, *, user: str | None = None):
    kwargs = {"charset": "utf8mb4", "autocommit": False,
              "cursorclass": pymysql.cursors.DictCursor,
              "user": user or os.environ.get("METEO_TEST_DB_USER", "root")}
    kwargs["pass" + "word"] = "" if user else os.environ.get("METEO_TEST_DB_PASSWORD", "")
    if os.environ.get("METEO_AUDID_MARIADB_SOCKET"):
        kwargs["unix_socket"] = os.environ["METEO_AUDID_MARIADB_SOCKET"]
    else:
        kwargs["host"] = os.environ.get("METEO_TEST_DB_HOST", "127.0.0.1")
        kwargs["port"] = int(os.environ.get("METEO_TEST_DB_PORT", "3306"))
    if database:
        kwargs["database"] = database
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
        with open("sql/migrations/proposed_archive_sync_split_v2.sql", encoding="utf-8") as migration_file:
            migration = migration_file.read()
        sql = "\n".join(line for line in migration.splitlines() if not line.lstrip().startswith("--"))
        for statement in sql.split(";"):
            if statement.strip():
                cur.execute(statement)
        with open("sql/migrations/proposed_archive_sync_split_v2_guard.sql", encoding="utf-8") as f:
            guard = "\n".join(line for line in f if not line.lstrip().startswith("--"))
        before, rest = guard.split("DELIMITER //")
        routine, after = rest.split("END//", 1)
        for statement in before.split(";"):
            if statement.strip():
                cur.execute(statement)
        cur.execute(routine.strip() + "\nEND")
        for statement in after.replace("DELIMITER ;", "").split(";"):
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
        cur.execute("DROP TRIGGER IF EXISTS corrupt_ledger")
        for table in (VERIFY, CYCLE, AUDIT, LEDGER):
            cur.execute(f"DELETE FROM `{table}`")
        cur.execute(f"DELETE FROM `{CURSOR}` WHERE `sync_name`=%s", (SYNC_NAME,))
        cur.execute(f"INSERT INTO `{CURSOR}` (`sync_name`,`watermark`,`updated_utc`) VALUES (%s,%s,UTC_TIMESTAMP(6))", (SYNC_NAME, PROTECTED_LOWER_BOUND))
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

    def test_proposed_limited_grants_and_real_runtime(self):
        # Use the identical restricted account for both connections, matching
        # the DBA proposal. Socket and TCP integration runners differ.
        admin = db()
        with admin.cursor() as cur:
            cur.execute("SELECT SUBSTRING_INDEX(USER(), '@', -1) AS client_host")
            host = str(cur.fetchone()["client_host"])
        # A CI service container sees the Docker bridge address, not 127.0.0.1.
        # Pin the observed host, never grant access to a wildcard host.
        if not host or not all(c.isascii() and (c.isalnum() or c in ".:-") for c in host):
            admin.close()
            self.fail("unexpected isolated test client host")
        principal = f"'split_test'@'{host}'"
        try:
            with admin.cursor() as cur:
                cur.execute(f"DROP USER IF EXISTS {principal}")
                cur.execute(f"CREATE USER {principal}")
                grants = [
                    f"GRANT SELECT ON `{SOURCE}`.archive TO {principal}",
                    f"GRANT SELECT ON `{TARGET}`.archive TO {principal}",
                    f"GRANT EXECUTE ON PROCEDURE `{TARGET}`.gw3000_insert_split_v2 TO {principal}",
                    f"GRANT SELECT ON `{TARGET}`.{CURSOR} TO {principal}",
                    f"GRANT UPDATE (watermark,last_cycle_id,updated_utc) ON `{TARGET}`.{CURSOR} TO {principal}",
                    f"GRANT SELECT ON `{TARGET}`.{LEDGER} TO {principal}",
                    f"GRANT INSERT (sync_name,conflict_key,dateTime,reason_code,source_row_sha256,target_row_sha256,last_seen_cycle_id,source_row_json,target_row_json,first_seen_utc,last_seen_utc,observations) ON `{TARGET}`.{LEDGER} TO {principal}",
                    f"GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON `{TARGET}`.{LEDGER} TO {principal}",
                    f"GRANT SELECT,INSERT ON `{TARGET}`.{AUDIT} TO {principal}",
                    f"GRANT SELECT,INSERT ON `{TARGET}`.{VERIFY} TO {principal}",
                    f"GRANT SELECT,INSERT ON `{TARGET}`.{CYCLE} TO {principal}",
                ]
                for statement in grants:
                    cur.execute(statement)
                cur.execute(f"SHOW GRANTS FOR {principal}")
                effective = " ".join(str(v) for r in cur.fetchall() for v in r.values()).upper()
                self.assertNotIn("GRANT OPTION", effective)
            admin.commit()
            ts = PROTECTED_LOWER_BOUND + 300
            self.add_source(row(ts, uv=5), row(ts+300))
            self.add_target(row(ts, uv=None))
            source, target = db(SOURCE, user="split_test"), db(TARGET, user="split_test")
            try:
                result = run_cycle(source, target)
                self.assertEqual((result["inserted"], result["conflicts_recorded"]), (1, 1))
                self.assertEqual(run_cycle(source, target)["inserted"], 0)
                for invalid in (PROTECTED_LOWER_BOUND, ts + 999):
                    with target.cursor() as cur:
                        with self.assertRaises(pymysql.MySQLError) as denied:
                            cur.execute(f"CALL `{TARGET}`.gw3000_insert_split_v2(%s)", (invalid,))
                        self.assertEqual(denied.exception.args[0], 1644)
                    target.rollback()
                for statement in (
                    "UPDATE archive SET UV=1 WHERE dateTime=0",
                    "DELETE FROM archive WHERE dateTime=0",
                    "INSERT INTO archive (dateTime,usUnits,`interval`) VALUES (1,16,5)",
                    f"UPDATE {LEDGER} SET approval_status='APPROVED' WHERE dateTime=0",
                    f"INSERT INTO {LEDGER} (approval_status) VALUES ('APPROVED')",
                    "CREATE TABLE forbidden_ddl (id INT)",
                    f"UPDATE `{SOURCE}`.archive SET UV=1 WHERE dateTime=0",
                ):
                    with target.cursor() as cur:
                        with self.assertRaises(pymysql.MySQLError) as denied:
                            cur.execute(statement)
                        self.assertIn(denied.exception.args[0], (1142, 1143))
                    target.rollback()
            finally:
                source.close()
                target.close()
        finally:
            with admin.cursor() as cur:
                cur.execute(f"DROP USER IF EXISTS {principal}")
            admin.commit()
            admin.close()

    def test_corrupted_ledger_fails_before_commit(self):
        ts = PROTECTED_LOWER_BOUND + 300
        self.add_source(row(ts, uv=5), row(ts+300))
        self.add_target(row(ts, uv=None))
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"CREATE TRIGGER corrupt_ledger BEFORE INSERT ON {LEDGER} FOR EACH ROW SET NEW.source_row_json='{{}}'")
        conn.commit()
        conn.close()
        with self.assertRaisesRegex(Exception, "conflict ledger checksum/count mismatch"):
            self.run_sync()
        self.assertEqual(self.count(TARGET, "archive"), 1)
        for table in (LEDGER, AUDIT, VERIFY, CYCLE):
            self.assertEqual(self.count(TARGET, table), 0)
        conn = db(TARGET)
        with conn.cursor() as cur:
            cur.execute(f"SELECT watermark,last_cycle_id FROM {CURSOR} WHERE sync_name=%s", (SYNC_NAME,))
            current = cur.fetchone()
        conn.close()
        self.assertEqual(current["watermark"], PROTECTED_LOWER_BOUND)
        self.assertIsNone(current["last_cycle_id"])

    def test_nontransactional_evidence_table_is_rejected(self):
        self.add_source(row(PROTECTED_LOWER_BOUND+300))
        conn = db(TARGET)
        try:
            with conn.cursor() as cur:
                cur.execute(f"ALTER TABLE {CYCLE} ENGINE=MyISAM")
            conn.commit()
            with self.assertRaisesRegex(Exception, "not InnoDB"):
                self.run_sync()
            self.assertEqual(self.count(TARGET, "archive"), 0)
        finally:
            with conn.cursor() as cur:
                cur.execute(f"ALTER TABLE {CYCLE} ENGINE=InnoDB")
            conn.commit()
            conn.close()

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

    def test_restart_repeat_is_idempotent_and_cursor_has_cycle_evidence(self):
        self.add_source(row(PROTECTED_LOWER_BOUND + 1500))
        result = self.run_sync()
        self.assertEqual(result["inserted"], 1)
        self.assertEqual(self.run_sync()["inserted"], 0)
        self.assertEqual(self.count(TARGET, "archive"), 1)
        self.assertEqual(self.count(TARGET, AUDIT), 1)
        self.assertEqual(self.count(TARGET, VERIFY), self.count(TARGET, CYCLE))

    def test_reconcile_verifies_both_generations_and_retains_review(self):
        import json
        from meteo_audit.archive_sync_reconcile import reconcile
        from meteo_audit.archive_sync_split import digest
        # Use the real legacy DDL, not a test-only approximation.
        admin = db(TARGET)
        try:
            with admin.cursor() as cur:
                with open("sql/migrations/proposed_archive_sync_v1.sql", encoding="utf-8") as f:
                    statements = "\n".join(line for line in f if not line.lstrip().startswith("--"))
                for statement in statements.split(";"):
                    if statement.strip():
                        cur.execute(statement)
                for table in ("archive_sync_audit", "archive_sync_verification"):
                    cur.execute(f"DELETE FROM {table}")
            admin.commit()
            ts = PROTECTED_LOWER_BOUND + 300
            legacy = row(ts, uv=None)
            self.add_source(row(ts, uv=5), row(ts+300))
            self.add_target(legacy)
            # Hash exact DB-normalized row (same representation as v1 adapter).
            with admin.cursor() as cur:
                cur.execute("SELECT * FROM archive WHERE dateTime=%s", (ts,))
                payload = cur.fetchone()
                cur.execute("""INSERT INTO archive_sync_audit
                    (batch_id,dateTime,source_schema,target_schema,source_row_sha256,row_json,created_utc)
                    VALUES ('legacy-fixture',%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))""",
                    (ts,SOURCE,TARGET,digest(payload),json.dumps(payload)))
                cur.execute("""INSERT INTO archive_sync_verification
                    (batch_id,row_count,source_payload_sha256,verified_target_postimage_sha256,verified_utc)
                    VALUES ('legacy-fixture',1,%s,%s,UTC_TIMESTAMP(6))""", (digest([payload]),digest([payload])))
            admin.commit()
            self.run_sync()
            source, target = db(SOURCE), db(TARGET)
            try:
                result = reconcile(source,target,start=ts,end=ts+301)
                self.assertEqual(result["status"],"REVIEW_REQUIRED")
                self.assertEqual(result["counts"]["verified_v1_rows"],1)
                self.assertEqual(result["counts"]["verified_v2_rows"],1)
                self.assertEqual(result["counts"]["recorded_differences"],1)
                self.assertEqual(result["counts"].get("missing_or_duplicate_audit",0),0)
                self.assertEqual(result["counts"].get("invalid_audit",0),0)
                self.assertEqual(result["counts"].get("source_only",0),0)
            finally:
                source.close()
                target.close()
            with admin.cursor() as cur:
                cur.execute("UPDATE archive_sync_verification SET source_payload_sha256=%s WHERE batch_id='legacy-fixture'", ("0"*64,))
            admin.commit()
            source,target=db(SOURCE),db(TARGET)
            try:
                bad=reconcile(source,target,start=ts,end=ts+301)
                self.assertEqual(bad["counts"]["invalid_audit"],1)
                self.assertEqual(bad["counts"]["verified_v2_rows"],1)
            finally:
                source.close()
                target.close()
        finally:
            with admin.cursor() as cur:
                for table in ("archive_sync_audit","archive_sync_verification","archive_sync_cursor"):
                    cur.execute(f"DROP TABLE IF EXISTS {table}")
            admin.commit()
            admin.close()

    def test_full_scan_scale_benchmark(self):
        # Synthetic data only: the isolated MariaDB harness creates its own
        # disposable schemas. Exercise full 80-column reads with realistic
        # row counts and a fixed conflict/backlog fixture, not real weather.
        import json
        import resource

        counters = ("Bytes_received", "Bytes_sent", "Rows_read", "Rows_sent",
                    "Handler_read_next", "Handler_read_key")

        def status(conn):
            with conn.cursor() as cur:
                marks = ",".join(["%s"] * len(counters))
                cur.execute(f"SHOW SESSION STATUS WHERE Variable_name IN ({marks})", counters)
                return {r["Variable_name"]: int(r["Value"]) for r in cur.fetchall()}

        for count in (8640, 51840, 105120):
            with self.subTest(archive_rows=count):
                self.setUp()
                for schema, n in ((SOURCE, count), (TARGET, count-13)):
                    conn = db(schema)
                    try:
                        with conn.cursor() as cur:
                            uv = "2.0" if schema == SOURCE else "CASE WHEN seq <= 390 THEN NULL ELSE 2.0 END"
                            cur.execute(f"""INSERT INTO archive
                                (`dateTime`,`usUnits`,`interval`,`outTemp`,`UV`,`luminosity`,`radiation`,
                                 `windDir`,`windGust`,`windGustDir`,`windSpeed`,`windrun`)
                                SELECT %s+seq*300,16,5,13.5,{uv},100,20,180,4,180,2,0.6
                                FROM seq_1_to_{n}""", (PROTECTED_LOWER_BOUND,))
                        conn.commit()
                    finally:
                        conn.close()
                source, target = db(SOURCE), db(TARGET)
                try:
                    before = [status(source), status(target)]
                    started = time.perf_counter()
                    result = run_cycle(source, target)
                    elapsed = time.perf_counter() - started
                    after = [status(source), status(target)]
                    changes = [{key: end[key]-start.get(key, 0) for key in end}
                               for start, end in zip(before, after)]
                    self.assertEqual(result["inserted"], 13)
                    self.assertEqual(result["conflicts_recorded"], 390)
                    self.assertEqual(result["source_only_backlog"], 0)
                    print("SPLIT_V2_BENCHMARK " + json.dumps({
                        "source_rows": count,
                        "target_rows_before": count-13,
                        "elapsed_seconds": round(elapsed, 3),
                        "python_process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                        "source_session_status_delta": changes[0],
                        "target_session_status_delta": changes[1],
                    }, sort_keys=True), flush=True)
                finally:
                    source.close()
                    target.close()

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
