"""Fail-closed, insert-only archive sync with an independent conflict lane.

This v2 path is opt-in. Its schema is proposal-only and no existing v1 cursor
is read or modified. It deliberately never updates or deletes archive rows.
"""
from __future__ import annotations

import hashlib
import json
import math
from numbers import Real
import uuid
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Mapping

from .archive_sync import ARCHIVE_FIELDS, EXPECTED_INTERVAL_MINUTES, EXPECTED_US_UNITS, PROTECTED_LOWER_BOUND, SyncError
from .archive_sync_writer import TARGET_SCHEMA, SOURCE_SCHEMA, _db_values_equal, _qi, _fetch_dicts

SYNC_NAME = "gw3000-split-v2"
CURSOR = "archive_sync_split_v2_cursor"
LEDGER = "archive_sync_split_v2_conflict_ledger"
CYCLE = "archive_sync_split_v2_cycle"
AUDIT = "archive_sync_split_v2_insert_audit"
VERIFY = "archive_sync_split_v2_verification"
BATCH_SIZE = 100
# Same named lock as the v1 insert writer. Do not run both timers.
WRITER_LOCK = "loucka_archive_insert_sync"


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=str)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _row_hash(row: Mapping[str, Any] | None) -> str:
    return digest(dict(row)) if row is not None else "0" * 64


def _fields() -> str:
    return ",".join(_qi(x) for x in sorted(ARCHIVE_FIELDS))


def _prepare_session(connection: Any, *, readonly: bool) -> None:
    """Pin the snapshot semantics rather than relying on server defaults."""
    cur = connection.cursor()
    try:
        cur.execute("SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        cur.execute("SET SESSION TRANSACTION " + ("READ ONLY" if readonly else "READ WRITE"))
        cur.execute("SELECT @@session.tx_isolation AS isolation_level, @@session.tx_read_only AS read_only, @@session.autocommit AS autocommit")
        row = cur.fetchone()
        values = list(row.values()) if isinstance(row, Mapping) else list(row)
        if str(values[0]).upper().replace(" ", "-") != "REPEATABLE-READ" or int(values[1]) != int(readonly) or int(values[2]) != 0:
            raise SyncError("unexpected transaction session settings")
    finally:
        cur.close()


def _require_innodb(connection: Any, schema: str, tables: tuple[str, ...]) -> None:
    """Reject nontransactional or missing tables before relying on rollback."""
    cur = connection.cursor()
    try:
        marks = ",".join(["%s"] * len(tables))
        cur.execute(f"SELECT TABLE_NAME, ENGINE FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME IN ({marks})", (schema, *tables))
        engines = {}
        for row in cur.fetchall():
            name, engine = list(row.values()) if isinstance(row, Mapping) else row
            engines[name] = str(engine).upper()
        if any(engines.get(table) != "INNODB" for table in tables):
            raise SyncError("required transactional tables are missing or not InnoDB")
    finally:
        cur.close()


def _load(connection: Any, schema: str, start: int, end: int) -> list[dict[str, Any]]:
    _require_innodb(connection, schema, ("archive",))
    cur = connection.cursor()
    try:
        cur.execute("SELECT column_name FROM information_schema.columns WHERE table_schema=%s AND table_name='archive' ORDER BY ordinal_position", (schema,))
        cols = [r[0] if not isinstance(r, Mapping) else r["column_name"] for r in cur.fetchall()]
        if len(cols) != len(ARCHIVE_FIELDS) or set(cols) != ARCHIVE_FIELDS:
            raise SyncError(f"{schema}.archive schema mismatch")
        cur.execute("""SELECT COUNT(*) AS n FROM (
          SELECT index_name FROM information_schema.statistics
          WHERE table_schema=%s AND table_name='archive' AND non_unique=0
          GROUP BY index_name HAVING GROUP_CONCAT(column_name ORDER BY seq_in_index)= 'dateTime'
        ) unique_timestamp_indexes""", (schema,))
        unique_row = cur.fetchone()
        unique_count = int(unique_row["n"] if isinstance(unique_row, Mapping) else unique_row[0])
        if unique_count < 1:
            raise SyncError(f"{schema}.archive lacks a single-column unique dateTime index")
        cur.execute(f"SELECT COUNT(*) AS row_count FROM `{schema}`.`archive` WHERE `dateTime` >= %s AND `dateTime` < %s", (start, end))
        count_row = cur.fetchone()
        expected_count = int(count_row["row_count"] if isinstance(count_row, Mapping) else count_row[0])
        cur.execute(f"SELECT {_fields()} FROM `{schema}`.`archive` WHERE `dateTime` >= %s AND `dateTime` < %s ORDER BY `dateTime`", (start, end))
        rows = _fetch_dicts(cur)
        if len(rows) != expected_count:
            raise SyncError(f"{schema}.archive snapshot incomplete: counted {expected_count}, read {len(rows)}")
        return rows
    finally:
        cur.close()


def _valid_source(row: Mapping[str, Any]) -> str | None:
    if set(row) != ARCHIVE_FIELDS:
        return "SCHEMA_MISMATCH"
    if type(row.get("dateTime")) is not int or row["dateTime"] <= PROTECTED_LOWER_BOUND:
        return "OUTSIDE_PROTECTED_FENCE"
    if row.get("usUnits") != EXPECTED_US_UNITS:
        return "UNEXPECTED_UNITS"
    if row.get("interval") != EXPECTED_INTERVAL_MINUTES:
        return "UNEXPECTED_INTERVAL"
    for field in ARCHIVE_FIELDS - {"dateTime", "usUnits", "interval"}:
        value = row.get(field)
        if value is not None and (isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(float(value))):
            return "NON_NUMERIC_OR_NONFINITE_VALUE"
    if not any(row.get(field) is not None for field in ARCHIVE_FIELDS - {"dateTime", "usUnits", "interval"}):
        return "ALL_FIELDS_NULL"
    return None


def _conflict(ts: int, reason: str, source: Mapping[str, Any] | None, target: Mapping[str, Any] | None) -> dict[str, Any]:
    sh, th = _row_hash(source), _row_hash(target)
    identity = {"sync_name": SYNC_NAME, "dateTime": ts, "reason_code": reason,
                "source_row_sha256": sh, "target_row_sha256": th}
    return {**identity, "conflict_key": digest(identity),
            "source_row_json": canonical(dict(source)) if source is not None else None,
            "target_row_json": canonical(dict(target)) if target is not None else None}


def _plan(source_rows: list[dict[str, Any]], target_rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    src: dict[int, dict[str, Any]] = {}
    tgt: dict[int, dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    duplicate_source_timestamps: set[int] = set()
    for row in source_rows:
        ts = row.get("dateTime")
        if type(ts) is not int:
            raise SyncError("source dateTime is not an integer")
        if ts in src:
            duplicate_source_timestamps.add(ts)
            conflicts.append(_conflict(ts, "DUPLICATE_SOURCE_TIMESTAMP", row, src[ts]))
        else:
            src[ts] = row
    for row in target_rows:
        ts = row.get("dateTime")
        if type(ts) is not int:
            raise SyncError("target dateTime is not an integer")
        if ts in tgt:
            raise SyncError(f"duplicate target timestamp {ts}; target integrity is uncertain")
        tgt[ts] = row
    inserts: list[dict[str, Any]] = []
    for ts, srow in sorted(src.items()):
        if ts in duplicate_source_timestamps:
            continue
        reason = _valid_source(srow)
        trow = tgt.get(ts)
        if reason:
            conflicts.append(_conflict(ts, reason, srow, trow))
        elif trow is None:
            inserts.append(srow)
        elif any(not _db_values_equal(srow[k], trow[k]) for k in ARCHIVE_FIELDS):
            fields = sorted(k for k in ARCHIVE_FIELDS if not _db_values_equal(srow[k], trow[k]))
            conflicts.append(_conflict(ts, "EXISTING_TARGET_DIFFERS:" + ",".join(fields), srow, trow))
    for ts, trow in sorted(tgt.items()):
        if ts not in src:
            conflicts.append(_conflict(ts, "TARGET_ONLY_ROW", None, trow))
    return inserts, conflicts


def _verify_precommit(cur: Any, inserted: list[dict[str, Any]]) -> str:
    if not inserted:
        return digest([])
    timestamps = [r["dateTime"] for r in inserted]
    marks = ",".join(["%s"] * len(timestamps))
    cur.execute(f"SELECT {_fields()} FROM `{TARGET_SCHEMA}`.`archive` WHERE `dateTime` IN ({marks}) ORDER BY `dateTime`", tuple(timestamps))
    rows = _fetch_dicts(cur)
    if len(rows) != len(inserted):
        raise SyncError("insert verification row count mismatch; aborting transaction")
    expected = {r["dateTime"]: r for r in inserted}
    for row in rows:
        for field in ARCHIVE_FIELDS:
            if not _db_values_equal(row[field], expected[row["dateTime"]][field]):
                raise SyncError(f"insert verification mismatch at {row['dateTime']}.{field}")
    return digest(rows)


def _validate_last_cycle(cur: Any, watermark: int, last_cycle_id: str | None) -> None:
    """Refuse new writes if the last atomic evidence bundle no longer agrees."""
    cur.execute(f"SELECT COUNT(*) AS n FROM `{TARGET_SCHEMA}`.`{CYCLE}`")
    count_row = cur.fetchone()
    cycle_count = int(count_row["n"] if isinstance(count_row, Mapping) else count_row[0])
    if last_cycle_id is None:
        if cycle_count:
            raise SyncError("cycle history exists but cursor has no last_cycle_id; integrity review required")
        return
    cur.execute(f"SELECT `previous_cursor`,`next_cursor`,`source_snapshot_sha256`,`conflict_set_sha256`,`inserted_count`,`conflict_count` FROM `{TARGET_SCHEMA}`.`{CYCLE}` WHERE `cycle_id`=%s AND `sync_name`=%s", (last_cycle_id,SYNC_NAME))
    cycle = cur.fetchone()
    if cycle is None:
        raise SyncError("cursor points to a missing cycle; integrity review required")
    get = lambda row, name, idx: row[name] if isinstance(row, Mapping) else row[idx]
    if int(get(cycle,"next_cursor",1)) != watermark:
        raise SyncError("cursor and last cycle watermark disagree")
    cur.execute(f"SELECT `inserted_count`,`source_snapshot_sha256`,`conflict_set_sha256`,`target_postimage_sha256` FROM `{TARGET_SCHEMA}`.`{VERIFY}` WHERE `cycle_id`=%s", (last_cycle_id,))
    verification = cur.fetchone()
    if verification is None:
        raise SyncError("last cycle is missing atomic verification evidence")
    if int(get(verification,"inserted_count",0)) != int(get(cycle,"inserted_count",4)) or get(verification,"source_snapshot_sha256",1) != get(cycle,"source_snapshot_sha256",2) or get(verification,"conflict_set_sha256",2) != get(cycle,"conflict_set_sha256",3):
        raise SyncError("cycle and verification manifests disagree")
    cur.execute(f"SELECT `dateTime`,`source_row_sha256`,`row_json` FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE `cycle_id`=%s ORDER BY `dateTime`", (last_cycle_id,))
    audit = _fetch_dicts(cur)
    if len(audit) != int(get(cycle,"inserted_count",4)):
        raise SyncError("last cycle insert audit count mismatch")
    ts = [int(row["dateTime"]) for row in audit]
    if ts:
        marks = ",".join(["%s"] * len(ts))
        cur.execute(f"SELECT {_fields()} FROM `{TARGET_SCHEMA}`.`archive` WHERE `dateTime` IN ({marks}) ORDER BY `dateTime`", tuple(ts))
        live = _fetch_dicts(cur)
    else:
        live = []
    expected_by_ts = {}
    for entry in audit:
        payload = entry["row_json"]
        if isinstance(payload, str): payload = json.loads(payload)
        if digest(payload) != entry["source_row_sha256"]:
            raise SyncError("last cycle audit payload hash mismatch")
        expected_by_ts[int(entry["dateTime"])] = payload
    if len(live) != len(audit):
        raise SyncError("last cycle archive postimage is missing rows")
    for row in live:
        expected = expected_by_ts[row["dateTime"]]
        if any(not _db_values_equal(row[field], expected[field]) for field in ARCHIVE_FIELDS):
            raise SyncError("last cycle archive postimage differs from audit payload")
    if digest(live) != get(verification,"target_postimage_sha256",3):
        raise SyncError("last cycle target postimage checksum mismatch")
    cur.execute(f"SELECT `conflict_key`,`dateTime`,`reason_code`,`source_row_sha256`,`target_row_sha256`,`source_row_json`,`target_row_json` FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE `last_seen_cycle_id`=%s ORDER BY `dateTime`,`reason_code`,`source_row_sha256`,`target_row_sha256`", (last_cycle_id,))
    ledger_rows = _fetch_dicts(cur)
    reconstructed = []
    for item in ledger_rows:
        reconstructed.append({"sync_name":SYNC_NAME,"dateTime":int(item["dateTime"]),"reason_code":item["reason_code"],
                              "source_row_sha256":item["source_row_sha256"],"target_row_sha256":item["target_row_sha256"],
                              "conflict_key":item["conflict_key"],"source_row_json":item["source_row_json"],
                              "target_row_json":item["target_row_json"]})
    if len(ledger_rows) != int(get(cycle,"conflict_count",5)) or digest(reconstructed) != get(cycle,"conflict_set_sha256",3):
        raise SyncError("last cycle conflict ledger checksum/count mismatch")


def preview_cycle(source_connection: Any, target_connection: Any, *, batch_size: int = BATCH_SIZE) -> dict[str, Any]:
    """Read-only full-window preview; it never creates/seeds/changes the v2 cursor."""
    if not 1 <= batch_size <= BATCH_SIZE:
        raise SyncError("batch_size must be between 1 and 100")
    _prepare_session(source_connection, readonly=True)
    _prepare_session(target_connection, readonly=True)
    _require_innodb(target_connection, TARGET_SCHEMA, ("archive", CURSOR, LEDGER, CYCLE, AUDIT, VERIFY))
    cur = target_connection.cursor()
    try:
        cur.execute(f"SELECT `watermark`,`last_cycle_id` FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE `sync_name`=%s", (SYNC_NAME,))
        stored = cur.fetchone()
        if stored is None:
            raise SyncError("split-v2 cursor was not explicitly seeded by the approved migration")
        watermark = int(stored["watermark"] if isinstance(stored, Mapping) else stored[0])
        last_cycle_id = stored.get("last_cycle_id") if isinstance(stored, Mapping) else stored[1]
        _validate_last_cycle(cur, watermark, last_cycle_id)
    finally:
        cur.close()
    source_connection.begin()
    try:
        source_cur = source_connection.cursor()
        try:
            source_cur.execute("SELECT MAX(`dateTime`) FROM `pocasi-loucka.eu`.`archive` WHERE `dateTime` > %s", (PROTECTED_LOWER_BOUND,))
            result = source_cur.fetchone()
        finally:
            source_cur.close()
        source_max = result[0] if not isinstance(result, Mapping) else next(iter(result.values()))
        end = int(source_max) + 1 if source_max is not None else PROTECTED_LOWER_BOUND + 1
        start = PROTECTED_LOWER_BOUND + 1
        source_rows = _load(source_connection, SOURCE_SCHEMA, start, end)
        source_connection.commit()
    except Exception:
        source_connection.rollback()
        raise
    target_rows = _load(target_connection, TARGET_SCHEMA, start, end)
    inserts, conflicts = _plan(source_rows, target_rows)
    conflicts = list({item["conflict_key"]: item for item in conflicts}.values())
    conflicts.sort(key=lambda x: (x["dateTime"],x["reason_code"],x["source_row_sha256"],x["target_row_sha256"]))
    batch = inserts[:batch_size]
    reasons: dict[str,int] = {}
    for item in conflicts:
        prefix = item["reason_code"].split(":",1)[0]
        reasons[prefix] = reasons.get(prefix,0)+1
    return {"mode":"READ_ONLY_PREVIEW","cursor":watermark,"source_max":source_max,
            "captured_source_rows":len(source_rows),"would_insert_in_next_cycle":len(batch),
            "source_only_backlog":len(inserts),"conflicts":len(conflicts),"conflicts_by_reason":reasons,
            "source_snapshot_sha256":digest(source_rows),"conflict_set_sha256":digest(conflicts),
            "next_batch_sha256":digest(batch)}


def run_cycle(source_connection: Any, target_connection: Any, *, batch_size: int = BATCH_SIZE) -> dict[str, Any]:
    """Capture source, then atomically ledger conflicts and append a bounded batch.

    The DBA must first install the separate v2 tables and seed the new cursor at
    the protected fence. Missing cursor/table/rights is a hard failure.
    """
    if not 1 <= batch_size <= BATCH_SIZE:
        raise SyncError("batch_size must be between 1 and 100")
    _prepare_session(source_connection, readonly=True)
    _prepare_session(target_connection, readonly=False)
    lock_cur = target_connection.cursor()
    lock_cur.execute("SELECT GET_LOCK(%s, 30)", (WRITER_LOCK,))
    locked = lock_cur.fetchone()
    locked = next(iter(locked.values())) if isinstance(locked, Mapping) else locked[0]
    if locked != 1:
        lock_cur.close()
        raise SyncError("could not acquire split-v2 single-writer lock")
    source_transaction_open = False
    cur = None
    try:
        target_connection.begin()
        _require_innodb(target_connection, TARGET_SCHEMA, ("archive", CURSOR, LEDGER, CYCLE, AUDIT, VERIFY))
        cur = target_connection.cursor()
        cur.execute(f"SELECT `watermark`,`last_cycle_id` FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE `sync_name`=%s FOR UPDATE", (SYNC_NAME,))
        stored = cur.fetchone()
        if stored is None:
            raise SyncError("split-v2 cursor was not explicitly seeded by the approved migration")
        watermark = int(stored["watermark"] if isinstance(stored, Mapping) else stored[0])
        last_cycle_id = stored.get("last_cycle_id") if isinstance(stored, Mapping) else stored[1]
        if watermark < PROTECTED_LOWER_BOUND:
            raise SyncError("split-v2 cursor is below the protected lower bound")
        _validate_last_cycle(cur, watermark, last_cycle_id)
        source_connection.begin()
        source_transaction_open = True
        source_cur = source_connection.cursor()
        try:
            source_cur.execute("SELECT MAX(`dateTime`) FROM `pocasi-loucka.eu`.`archive` WHERE `dateTime` > %s", (PROTECTED_LOWER_BOUND,))
            result = source_cur.fetchone()
        finally:
            source_cur.close()
        source_max = result[0] if not isinstance(result, Mapping) else next(iter(result.values()))
        end = int(source_max) + 1 if source_max is not None else PROTECTED_LOWER_BOUND + 1
        start = PROTECTED_LOWER_BOUND + 1
        source_rows = _load(source_connection, SOURCE_SCHEMA, start, end)
        source_connection.commit()
        source_transaction_open = False
        target_rows = _load(target_connection, TARGET_SCHEMA, start, end)
        inserts, conflicts = _plan(source_rows, target_rows)
        conflicts = list({item["conflict_key"]: item for item in conflicts}.values())
        conflicts.sort(key=lambda x: (x["dateTime"], x["reason_code"], x["source_row_sha256"], x["target_row_sha256"]))
        batch = inserts[:batch_size]
        remaining = inserts[len(batch):]
        next_cursor = int(batch[-1]["dateTime"]) if remaining and batch else (end - 1 if source_max is not None else watermark)
        if next_cursor < watermark:
            next_cursor = watermark
        cycle_id = hashlib.sha256(f"{SYNC_NAME}:{watermark}:{end}:{digest(source_rows)}:{uuid.uuid4()}".encode()).hexdigest()
        source_hash, conflict_hash = digest(source_rows), digest(conflicts)
        fields = sorted(ARCHIVE_FIELDS)
        insert_sql = f"INSERT INTO `{TARGET_SCHEMA}`.`archive` ({','.join(_qi(c) for c in fields)}) VALUES ({','.join(['%s']*len(fields))})"
        # Re-lock and confirm cursor after planning; no old cursor is consulted.
        cur.execute(f"SELECT `watermark`,`last_cycle_id` FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE `sync_name`=%s FOR UPDATE", (SYNC_NAME,))
        locked_cursor = cur.fetchone()
        current = int(locked_cursor["watermark"] if isinstance(locked_cursor, Mapping) else locked_cursor[0])
        if current != watermark:
            raise SyncError("split-v2 cursor changed during planning; retry from fresh snapshot")
        for item in conflicts:
            # MariaDB checks UPDATE privileges for INSERT ... ON DUPLICATE
            # KEY UPDATE on additional insert columns. Use explicit operations
            # under the shared writer lock instead of widening immutable grants.
            cur.execute(f"SELECT conflict_key FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE conflict_key=%s FOR UPDATE",
                        (item["conflict_key"],))
            if cur.fetchone() is None:
                cur.execute(f"""INSERT INTO `{TARGET_SCHEMA}`.`{LEDGER}`
                  (`sync_name`,`conflict_key`,`dateTime`,`reason_code`,`source_row_sha256`,`target_row_sha256`,`last_seen_cycle_id`,
                   `source_row_json`,`target_row_json`,`first_seen_utc`,`last_seen_utc`,`observations`)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6),1)""",
                            (SYNC_NAME,item["conflict_key"],item["dateTime"],item["reason_code"],item["source_row_sha256"],item["target_row_sha256"],cycle_id,item["source_row_json"],item["target_row_json"]))
            else:
                cur.execute(f"""UPDATE `{TARGET_SCHEMA}`.`{LEDGER}`
                    SET last_seen_utc=UTC_TIMESTAMP(6),last_seen_cycle_id=%s,observations=observations+1
                    WHERE conflict_key=%s""", (cycle_id,item["conflict_key"]))
                if cur.rowcount != 1:
                    raise SyncError("conflict observation update mismatch")
        for row in batch:
            vals = tuple(row[c] for c in fields)
            cur.execute(insert_sql, vals)
            rh = _row_hash(row)
            cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{AUDIT}` (`cycle_id`,`dateTime`,`source_row_sha256`,`row_json`,`created_utc`) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(6))",
                        (cycle_id,row["dateTime"],rh,canonical(row)))
        post_hash = _verify_precommit(cur, batch)
        cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{VERIFY}` (`cycle_id`,`inserted_count`,`source_snapshot_sha256`,`conflict_set_sha256`,`target_postimage_sha256`,`verified_utc`) VALUES (%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))",
                    (cycle_id,len(batch),source_hash,conflict_hash,post_hash))
        cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{CYCLE}` (`cycle_id`,`sync_name`,`previous_cursor`,`next_cursor`,`source_snapshot_sha256`,`conflict_set_sha256`,`inserted_count`,`conflict_count`,`created_utc`) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))",
                    (cycle_id,SYNC_NAME,watermark,next_cursor,source_hash,conflict_hash,len(batch),len(conflicts)))
        cur.execute(f"UPDATE `{TARGET_SCHEMA}`.`{CURSOR}` SET `watermark`=%s,`last_cycle_id`=%s,`updated_utc`=UTC_TIMESTAMP(6) WHERE `sync_name`=%s AND `watermark`=%s",
                    (next_cursor,cycle_id,SYNC_NAME,watermark))
        if cur.rowcount != 1:
            raise SyncError("cursor compare-and-swap failed")
        # Read back the actual ledger, audit, cursor and postimages in this
        # transaction; a trigger or unexpected transformation must not commit.
        cur.execute(f"SELECT watermark,last_cycle_id FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE sync_name=%s", (SYNC_NAME,))
        post_cursor = cur.fetchone()
        actual = list(post_cursor.values()) if isinstance(post_cursor, Mapping) else post_cursor
        if actual is None or int(actual[0]) != next_cursor or actual[1] != cycle_id:
            raise SyncError("cursor postimage mismatch")
        _validate_last_cycle(cur, next_cursor, cycle_id)
        target_connection.commit()
        return {"cycle_id":cycle_id,"previous_cursor":watermark,"cursor":next_cursor,
                "inserted":len(batch),"source_only_backlog":len(remaining),"conflicts_recorded":len(conflicts),
                "source_snapshot_sha256":source_hash,"conflict_set_sha256":conflict_hash,
                "target_postimage_sha256":post_hash,"status":"CONFLICTS_RECORDED" if conflicts else "OK"}
    except Exception:
        if source_transaction_open:
            try:
                source_connection.rollback()
            except Exception:
                pass
        try:
            target_connection.rollback()
        except Exception:
            pass
        raise
    finally:
        try:
            lock_cur.execute("SELECT RELEASE_LOCK(%s)", (WRITER_LOCK,))
        except Exception:
            pass
        try:
            lock_cur.close()
        except Exception:
            pass
        if cur is not None:
            try:
                cur.close()
            except Exception:
                pass


def monitoring_snapshot(source_connection: Any, target_connection: Any,
                        reconcile_paths: tuple[str, ...] = ()) -> dict[str, Any]:
    """Read-only counters for backlog, cursor age, conflicts, insert and reconcile times."""
    cur = target_connection.cursor()
    try:
        cur.execute(f"SELECT `watermark`,`updated_utc` FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE `sync_name`=%s", (SYNC_NAME,))
        cursor = cur.fetchone()
        if cursor is None:
            raise SyncError("split-v2 cursor is not installed")
        watermark = int(cursor["watermark"] if isinstance(cursor, Mapping) else cursor[0])
        cursor_updated = cursor["updated_utc"] if isinstance(cursor, Mapping) else cursor[1]
        cur.execute(f"SELECT COUNT(*) AS n FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE `resolution_status`='OPEN'")
        count_row = cur.fetchone()
        open_conflicts = int(count_row["n"] if isinstance(count_row, Mapping) else count_row[0])
        cur.execute(f"SELECT MIN(`first_seen_utc`) AS value FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE `resolution_status`='OPEN'")
        oldest = cur.fetchone()
        oldest_conflict = oldest["value"] if isinstance(oldest, Mapping) else oldest[0]
        cur.execute(f"SELECT MAX(a.`created_utc`) AS value FROM `{TARGET_SCHEMA}`.`{AUDIT}` a")
        inserted = cur.fetchone()
        last_insert = inserted["value"] if isinstance(inserted, Mapping) else inserted[0]
        cur.execute(f"SELECT MAX(`created_utc`) AS value FROM `{TARGET_SCHEMA}`.`{CYCLE}`")
        cycle = cur.fetchone()
        last_cycle = cycle["value"] if isinstance(cycle, Mapping) else cycle[0]
    finally:
        cur.close()
    backlog_cur = source_connection.cursor()
    try:
        backlog_cur.execute(f"SELECT `dateTime` FROM `{SOURCE_SCHEMA}`.`archive` WHERE `dateTime`>%s ORDER BY `dateTime`", (PROTECTED_LOWER_BOUND,))
        source_timestamps = [int(r["dateTime"] if isinstance(r, Mapping) else r[0]) for r in backlog_cur.fetchall()]
    finally:
        backlog_cur.close()
    backlog = 0
    for offset in range(0, len(source_timestamps), 1000):
        batch = source_timestamps[offset:offset+1000]
        marks = ",".join(["%s"] * len(batch))
        check_cur = target_connection.cursor()
        try:
            check_cur.execute(f"SELECT `dateTime` FROM `{TARGET_SCHEMA}`.`archive` WHERE `dateTime` IN ({marks})", tuple(batch))
            found = {int(r["dateTime"] if isinstance(r, Mapping) else r[0]) for r in check_cur.fetchall()}
            backlog += len(batch) - len(found)
        finally:
            check_cur.close()
    reconcile: dict[str, Any] = {}
    reconcile_times: list[str] = []
    for raw_path in reconcile_paths:
        path = Path(raw_path)
        key = path.stem
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            reconcile[key] = {"updated": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
                              "status": data.get("status") or data.get("result")}
            reconcile_times.append(reconcile[key]["updated"])
        except FileNotFoundError:
            reconcile[key] = {"status": "NO_LOCAL_EVIDENCE"}
        except (OSError, ValueError, TypeError):
            reconcile[key] = {"status": "UNREADABLE_EVIDENCE"}
    return {"sync_name": SYNC_NAME, "observed_utc": datetime.now(timezone.utc).isoformat(),
            "source_only_backlog": backlog, "cursor": watermark,
            "cursor_updated_utc": cursor_updated.isoformat() if hasattr(cursor_updated, "isoformat") else cursor_updated,
            "open_conflicts": open_conflicts,
            "oldest_open_conflict_utc": oldest_conflict.isoformat() if hasattr(oldest_conflict, "isoformat") else oldest_conflict,
            "last_successful_insert_utc": last_insert.isoformat() if hasattr(last_insert, "isoformat") else last_insert,
            "last_sync_cycle_utc": last_cycle.isoformat() if hasattr(last_cycle, "isoformat") else last_cycle,
            "last_reconciliation_utc": max(reconcile_times) if reconcile_times else None,
            "reconciliations": reconcile}
