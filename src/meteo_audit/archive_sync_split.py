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

SYNC_NAME = "gw3000-split-v2-fast"
HISTORY_SYNC_NAME = "gw3000-split-v2-history"
CURSOR = "archive_sync_split_v2_cursor"
HISTORY_CURSOR = "archive_sync_split_v2_history_cursor"
LEDGER = "archive_sync_split_v2_conflict_ledger"
CYCLE = "archive_sync_split_v2_cycle"
CYCLE_CONFLICT = "archive_sync_split_v2_cycle_conflict"
AUDIT = "archive_sync_audit"  # canonical evidence consumed by the v1 reconcilers
VERIFY = "archive_sync_verification"  # canonical verification consumed by the v1 reconcilers
WRITER_LOCK_NAME = "loucka_archive_insert_sync"  # shared with the v1 writer
BATCH_SIZE = 100
FAST_WINDOW_SECONDS = 86_400
DEFAULT_HISTORY_WINDOW_DAYS = 7
MAX_HISTORY_WINDOW_DAYS = 7
MAX_WINDOW_ROWS = 10_000  # abnormal density fails closed before materializing payloads


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False, default=str)


def digest(value: Any) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def _row_hash(row: Mapping[str, Any] | None) -> str:
    return digest(dict(row)) if row is not None else "0" * 64


def _fields() -> str:
    return ",".join(_qi(x) for x in sorted(ARCHIVE_FIELDS))


def _load(connection: Any, schema: str, start: int, end: int) -> list[dict[str, Any]]:
    cur = connection.cursor()
    try:
        cur.execute("SELECT engine FROM information_schema.tables WHERE table_schema=%s AND table_name='archive'", (schema,))
        engine_row = cur.fetchone()
        engine = engine_row["engine"] if isinstance(engine_row, Mapping) else (engine_row[0] if engine_row else None)
        if str(engine).upper() != "INNODB":
            raise SyncError(f"{schema}.archive must use InnoDB for transactionally consistent snapshots")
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
        if expected_count > MAX_WINDOW_ROWS:
            raise SyncError(f"{schema}.archive window has {expected_count} rows; bounded materialization limit is {MAX_WINDOW_ROWS}")
        cur.execute(f"SELECT {_fields()} FROM `{schema}`.`archive` WHERE `dateTime` >= %s AND `dateTime` < %s ORDER BY `dateTime`", (start, end))
        rows = _fetch_dicts(cur)
        if len(rows) != expected_count:
            raise SyncError(f"{schema}.archive snapshot incomplete: counted {expected_count}, read {len(rows)}")
        return rows
    finally:
        cur.close()


def _assert_target_engines(connection: Any) -> None:
    required = {"archive", CURSOR, HISTORY_CURSOR, LEDGER, CYCLE, CYCLE_CONFLICT, AUDIT, VERIFY}
    cur = connection.cursor()
    try:
        marks = ",".join(["%s"] * len(required))
        cur.execute(f"SELECT table_name,engine FROM information_schema.tables WHERE table_schema=%s AND table_name IN ({marks})", (TARGET_SCHEMA,*sorted(required)))
        engines = {row["table_name"]: row["engine"] for row in _fetch_dicts(cur)}
        if set(engines) != required or any(str(value).upper() != "INNODB" for value in engines.values()):
            raise SyncError("target archive, shared audit/verification and both v2 cursors/state must all be InnoDB")
    finally:
        cur.close()


def _assert_repeatable_read(connection: Any, role: str) -> None:
    cur = connection.cursor()
    try:
        cur.execute("SELECT @@tx_isolation AS isolation_level")
        row = cur.fetchone()
        value = row["isolation_level"] if isinstance(row, Mapping) else row[0]
        if str(value).replace("_","-").upper() not in {"REPEATABLE-READ","SERIALIZABLE"}:
            raise SyncError(f"{role} transaction isolation {value!r} cannot guarantee a stable snapshot")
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


def _plan(source_rows: list[dict[str, Any]], target_rows: list[dict[str, Any]],
          audited_timestamps: set[int] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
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
    audited_timestamps = audited_timestamps or set()
    for ts, srow in sorted(src.items()):
        if ts in duplicate_source_timestamps:
            continue
        reason = _valid_source(srow)
        trow = tgt.get(ts)
        if reason:
            conflicts.append(_conflict(ts, reason, srow, trow))
        elif trow is None:
            if ts in audited_timestamps:
                conflicts.append(_conflict(ts,"ORPHAN_V1_AUDIT_EXISTS",srow,None))
            else:
                inserts.append(srow)
        elif any(not _db_values_equal(srow[k], trow[k]) for k in ARCHIVE_FIELDS):
            fields = sorted(k for k in ARCHIVE_FIELDS if not _db_values_equal(srow[k], trow[k]))
            conflicts.append(_conflict(ts, "EXISTING_TARGET_DIFFERS:" + ",".join(fields), srow, trow))
    for ts, trow in sorted(tgt.items()):
        if ts not in src:
            conflicts.append(_conflict(ts, "TARGET_ONLY_ROW", None, trow))
    return inserts, conflicts


def _load_v1_audit_timestamps(connection: Any, start: int, end: int) -> set[int]:
    cur = connection.cursor()
    try:
        cur.execute(f"SELECT DISTINCT `dateTime` FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE `dateTime` >= %s AND `dateTime` < %s", (start,end))
        return {int(row["dateTime"] if isinstance(row, Mapping) else row[0]) for row in cur.fetchall()}
    finally:
        cur.close()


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


def _snapshot_ledger_rows(cur: Any, keys: list[str]) -> dict[str, dict[str, Any]]:
    """Read prior state so duplicate sightings cannot alter review decisions."""
    prior: dict[str, dict[str, Any]] = {}
    for offset in range(0, len(keys), 1000):
        chunk = keys[offset:offset+1000]
        marks = ",".join(["%s"] * len(chunk))
        cur.execute(f"SELECT `conflict_key`,`first_seen_utc`,`observations`,`approval_status`,`resolution_status` FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE `conflict_key` IN ({marks})", tuple(chunk))
        for row in _fetch_dicts(cur):
            prior[row["conflict_key"]] = row
    return prior


def _verify_ledger_rows(cur: Any, conflicts: list[dict[str, Any]], prior: Mapping[str, Mapping[str, Any]], cycle_id: str) -> None:
    """Verify the actual uncommitted ledger postimage and preserve prior decisions."""
    found: dict[str, dict[str, Any]] = {}
    keys = [x["conflict_key"] for x in conflicts]
    for offset in range(0, len(keys), 1000):
        chunk = keys[offset:offset+1000]
        if not chunk:
            continue
        marks = ",".join(["%s"] * len(chunk))
        cur.execute(f"SELECT `conflict_key`,`sync_name`,`dateTime`,`reason_code`,`source_row_sha256`,`target_row_sha256`,`last_seen_cycle_id`,`source_row_json`,`target_row_json`,`approval_status`,`resolution_status`,`first_seen_utc`,`last_seen_utc`,`observations` FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE `conflict_key` IN ({marks})", tuple(chunk))
        found.update((row["conflict_key"], row) for row in _fetch_dicts(cur))
    if set(found) != set(keys):
        raise SyncError("conflict ledger read-back count mismatch; transaction aborted")
    for expected in conflicts:
        actual = found[expected["conflict_key"]]
        identity = {name: expected[name] for name in ("sync_name","dateTime","reason_code","source_row_sha256","target_row_sha256")}
        if (actual["sync_name"] != expected["sync_name"] or int(actual["dateTime"]) != expected["dateTime"] or
            actual["reason_code"] != expected["reason_code"] or actual["source_row_sha256"] != expected["source_row_sha256"] or
            actual["target_row_sha256"] != expected["target_row_sha256"] or digest(identity) != actual["conflict_key"]):
            raise SyncError("conflict ledger identity/checksum mismatch; transaction aborted")
        for side, hash_field in (("source","source_row_sha256"),("target","target_row_sha256")):
            stored = actual[f"{side}_row_json"]
            expected_json = expected[f"{side}_row_json"]
            if stored is None:
                if expected_json is not None or actual[hash_field] != "0" * 64:
                    raise SyncError(f"conflict ledger {side} NULL payload/hash mismatch; transaction aborted")
                continue
            try:
                payload = json.loads(stored) if isinstance(stored, str) else dict(stored)
            except (TypeError, ValueError, json.JSONDecodeError) as exc:
                raise SyncError(f"conflict ledger {side} payload is unreadable; transaction aborted") from exc
            if not isinstance(payload, dict) or set(payload) != ARCHIVE_FIELDS or canonical(payload) != expected_json or _row_hash(payload) != actual[hash_field]:
                raise SyncError(f"conflict ledger {side} payload/checksum mismatch; transaction aborted")
        old = prior.get(expected["conflict_key"])
        expected_approval = old["approval_status"] if old else "UNAPPROVED"
        expected_resolution = old["resolution_status"] if old else "OPEN"
        expected_first_seen = old["first_seen_utc"] if old else actual["first_seen_utc"]
        expected_observations = int(old["observations"]) + 1 if old else 1
        if (actual["approval_status"] != expected_approval or actual["resolution_status"] != expected_resolution or
            actual["first_seen_utc"] != expected_first_seen or actual["last_seen_cycle_id"] != cycle_id or
            actual["last_seen_utc"] is None or int(actual["observations"]) != expected_observations):
            raise SyncError("conflict ledger state/observation mismatch; transaction aborted")


def _validate_last_cycle(cur: Any, watermark: int, last_cycle_id: str | None,
                         sync_name: str = SYNC_NAME) -> None:
    """Refuse new writes if the last atomic evidence bundle no longer agrees."""
    cur.execute(f"SELECT COUNT(*) AS n FROM `{TARGET_SCHEMA}`.`{CYCLE}` WHERE sync_name=%s", (sync_name,))
    count_row = cur.fetchone()
    cycle_count = int(count_row["n"] if isinstance(count_row, Mapping) else count_row[0])
    if last_cycle_id is None:
        if cycle_count:
            raise SyncError("cycle history exists but cursor has no last_cycle_id; integrity review required")
        return
    cur.execute(f"SELECT `batch_id`,`previous_cursor`,`next_cursor`,`source_snapshot_sha256`,`conflict_set_sha256`,`inserted_count`,`conflict_count` FROM `{TARGET_SCHEMA}`.`{CYCLE}` WHERE `cycle_id`=%s AND `sync_name`=%s", (last_cycle_id,sync_name))
    cycle = cur.fetchone()
    if cycle is None:
        raise SyncError("cursor points to a missing cycle; integrity review required")
    get = lambda row, name, idx: row[name] if isinstance(row, Mapping) else row[idx]
    batch_id = get(cycle,"batch_id",0)
    if int(get(cycle,"next_cursor",2)) != watermark:
        raise SyncError("cursor and last cycle watermark disagree")
    cur.execute(f"SELECT `row_count`,`source_payload_sha256`,`verified_target_postimage_sha256` FROM `{TARGET_SCHEMA}`.`{VERIFY}` WHERE `batch_id`=%s", (batch_id,))
    verification = cur.fetchone()
    if verification is None:
        raise SyncError("last cycle is missing atomic verification evidence")
    cur.execute(f"SELECT `dateTime`,`source_row_sha256`,`row_json` FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE `batch_id`=%s ORDER BY `dateTime`", (batch_id,))
    audit = _fetch_dicts(cur)
    if len(audit) != int(get(cycle,"inserted_count",5)) or len(audit) != int(get(verification,"row_count",0)):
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
    payload_rows = [expected_by_ts[ts] for ts in sorted(expected_by_ts)]
    if digest(payload_rows) != get(verification,"source_payload_sha256",1):
        raise SyncError("last cycle v1-compatible source payload hash mismatch")
    if len(live) != len(audit):
        raise SyncError("last cycle archive postimage is missing rows")
    for row in live:
        expected = expected_by_ts[row["dateTime"]]
        if any(not _db_values_equal(row[field], expected[field]) for field in ARCHIVE_FIELDS):
            raise SyncError("last cycle archive postimage differs from audit payload")
    if digest(live) != get(verification,"verified_target_postimage_sha256",2):
        raise SyncError("last cycle target postimage checksum mismatch")
    cur.execute(f"SELECT l.`conflict_key`,l.`dateTime`,l.`reason_code`,l.`source_row_sha256`,l.`target_row_sha256`,l.`source_row_json`,l.`target_row_json` FROM `{TARGET_SCHEMA}`.`{CYCLE_CONFLICT}` x JOIN `{TARGET_SCHEMA}`.`{LEDGER}` l ON l.`conflict_key`=x.`conflict_key` WHERE x.`cycle_id`=%s ORDER BY l.`dateTime`,l.`reason_code`,l.`source_row_sha256`,l.`target_row_sha256`", (last_cycle_id,))
    ledger_rows = _fetch_dicts(cur)
    reconstructed = []
    for item in ledger_rows:
        reconstructed.append({"sync_name":SYNC_NAME,"dateTime":int(item["dateTime"]),"reason_code":item["reason_code"],
                              "source_row_sha256":item["source_row_sha256"],"target_row_sha256":item["target_row_sha256"],
                              "conflict_key":item["conflict_key"],"source_row_json":item["source_row_json"],
                              "target_row_json":item["target_row_json"]})
    if len(ledger_rows) != int(get(cycle,"conflict_count",5)) or digest(reconstructed) != get(cycle,"conflict_set_sha256",3):
        raise SyncError("last cycle conflict ledger checksum/count mismatch")


def _max_source_timestamp(source_connection: Any, cur: Any) -> int:
    cur.execute(f"SELECT MAX(`dateTime`) AS `m` FROM `{SOURCE_SCHEMA}`.`archive`")
    row = cur.fetchone()
    value = row[0] if not isinstance(row, Mapping) else row["m"]
    return int(value) if value is not None else PROTECTED_LOWER_BOUND


def _window_state(cur: Any, lane: str, window_days: int) -> dict[str, Any]:
    if lane == "FAST":
        cur.execute(f"SELECT watermark,last_cycle_id,pending_start,pending_end,updated_utc FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE sync_name=%s FOR UPDATE", (SYNC_NAME,))
        row = cur.fetchone()
        if row is None:
            raise SyncError("fast cursor is not seeded")
        return {k: (row[k] if isinstance(row, Mapping) else row[i]) for i, k in enumerate(("watermark","last_cycle_id","pending_start","pending_end","updated_utc"))}
    cur.execute(f"SELECT pass_id,window_start,window_end,captured_upper,completed_pass_id,completed_pass_utc,last_cycle_id,updated_utc FROM `{TARGET_SCHEMA}`.`{HISTORY_CURSOR}` WHERE sync_name=%s FOR UPDATE", (HISTORY_SYNC_NAME,))
    row = cur.fetchone()
    if row is None:
        raise SyncError("historical cursor is not seeded")
    return {k: (row[k] if isinstance(row, Mapping) else row[i]) for i, k in enumerate(("pass_id","window_start","window_end","captured_upper","completed_pass_id","completed_pass_utc","last_cycle_id","updated_utc"))}


def _choose_window(state: Mapping[str, Any], lane: str, source_max: int, window_days: int) -> tuple[int, int, str | None, int]:
    upper = source_max + 1
    if lane == "FAST":
        if state["pending_start"] is not None and state["pending_end"] is not None:
            return int(state["pending_start"]), int(state["pending_end"]), None, int(state["pending_end"])
        end = max(PROTECTED_LOWER_BOUND + 1, upper)
        start = max(PROTECTED_LOWER_BOUND + 1, end - FAST_WINDOW_SECONDS)
        return start, end, None, end
    pass_id = str(state["pass_id"]) if state["pass_id"] else str(uuid.uuid4())
    start = int(state["window_start"])
    captured = int(state["captured_upper"]) if state["pass_id"] and state["captured_upper"] is not None else max(PROTECTED_LOWER_BOUND + 1, upper)
    if state["pass_id"] and state["window_end"] is not None:
        end = int(state["window_end"])
    else:
        end = min(start + window_days * 86_400, captured)
    if end < start:
        raise SyncError("historical cursor window is inverted")
    return start, end, pass_id, captured


def _preview(source_connection: Any, target_connection: Any, *, lane: str, batch_size: int,
             window_days: int) -> dict[str, Any]:
    if not 1 <= batch_size <= BATCH_SIZE:
        raise SyncError("batch_size must be between 1 and 100")
    if lane not in {"FAST", "HISTORY"}:
        raise SyncError("lane must be FAST or HISTORY")
    if not 1 <= window_days <= MAX_HISTORY_WINDOW_DAYS:
        raise SyncError(f"window_days must be between 1 and {MAX_HISTORY_WINDOW_DAYS}")
    _assert_target_engines(target_connection)
    tc = target_connection.cursor()
    try:
        state = _window_state(tc,lane,window_days)
        marker = int(state["watermark"]) if lane == "FAST" else int(state["window_start"])
        last_cycle = state["last_cycle_id"]
        _validate_last_cycle(tc,marker,last_cycle,SYNC_NAME if lane=="FAST" else HISTORY_SYNC_NAME)
    finally:
        tc.close()
    source_connection.begin()
    try:
        _assert_repeatable_read(source_connection,"source")
        sc=source_connection.cursor()
        try: source_max=_max_source_timestamp(source_connection,sc)
        finally: sc.close()
        start,end,pass_id,captured=_choose_window(state,lane,source_max,window_days)
        if end <= start:
            source_rows=[]
        else:
            source_rows=_load(source_connection,SOURCE_SCHEMA,start,end)
        source_connection.commit()
    except Exception:
        source_connection.rollback(); raise
    if end <= start:
        target_rows=[]; audited=set()
    else:
        target_rows=_load(target_connection,TARGET_SCHEMA,start,end)
        audited=_load_v1_audit_timestamps(target_connection,start,end)
    inserts,conflicts=_plan(source_rows,target_rows,audited)
    conflicts=list({item["conflict_key"]:item for item in conflicts}.values())
    conflicts.sort(key=lambda x:(x["dateTime"],x["reason_code"],x["source_row_sha256"],x["target_row_sha256"]))
    batch=inserts[:batch_size]
    return {"mode":"READ_ONLY_PREVIEW","lane":lane,"cursor":marker,"pass_id":pass_id,
            "window_start":start,"window_end_exclusive":end,"captured_upper":captured,
            "source_rows":len(source_rows),"captured_source_rows":len(source_rows),"would_insert":len(batch),"would_insert_in_next_cycle":len(batch),"source_only_backlog":len(inserts),
            "conflicts":len(conflicts),"source_snapshot_sha256":digest(source_rows),
            "conflict_set_sha256":digest(conflicts),"next_batch_sha256":digest(batch)}


def preview_cycle(source_connection: Any, target_connection: Any, *, batch_size: int = BATCH_SIZE,
                  lane: str = "FAST", window_days: int = DEFAULT_HISTORY_WINDOW_DAYS) -> dict[str, Any]:
    """Preview only one bounded window; never scans a whole archive."""
    return _preview(source_connection,target_connection,lane=lane,batch_size=batch_size,window_days=window_days)


def run_cycle(source_connection: Any, target_connection: Any, *, batch_size: int = BATCH_SIZE,
              lock_timeout_seconds: int = 30, lane: str = "FAST",
              window_days: int = DEFAULT_HISTORY_WINDOW_DAYS) -> dict[str, Any]:
    """Process one fast 24-hour overlap or one resumable historical window."""
    if not 1 <= batch_size <= BATCH_SIZE:
        raise SyncError("batch_size must be between 1 and 100")
    if type(lock_timeout_seconds) is not int or not 0 <= lock_timeout_seconds <= 30:
        raise SyncError("lock_timeout_seconds must be between 0 and 30")
    if lane not in {"FAST","HISTORY"}:
        raise SyncError("lane must be FAST or HISTORY")
    if not 1 <= window_days <= MAX_HISTORY_WINDOW_DAYS:
        raise SyncError(f"window_days must be between 1 and {MAX_HISTORY_WINDOW_DAYS}")
    lock_cur=target_connection.cursor()
    lock_cur.execute("SELECT GET_LOCK(%s,%s)",(WRITER_LOCK_NAME,lock_timeout_seconds))
    lockrow=lock_cur.fetchone(); acquired=next(iter(lockrow.values())) if isinstance(lockrow,Mapping) else lockrow[0]
    if acquired != 1:
        lock_cur.close(); raise SyncError("could not acquire split-v2 single-writer lock (shared with v1)")
    source_open=False; cur=None; started=datetime.now(timezone.utc); t0=__import__("time").monotonic()
    try:
        target_connection.begin()
        _assert_target_engines(target_connection)
        _assert_repeatable_read(target_connection,"target")
        cur=target_connection.cursor()
        state=_window_state(cur,lane,window_days)
        marker=int(state["watermark"]) if lane=="FAST" else int(state["window_start"])
        _validate_last_cycle(cur,marker,state["last_cycle_id"],SYNC_NAME if lane=="FAST" else HISTORY_SYNC_NAME)
        source_connection.begin(); source_open=True
        _assert_repeatable_read(source_connection,"source")
        sc=source_connection.cursor()
        try: source_max=_max_source_timestamp(source_connection,sc)
        finally: sc.close()
        start,end,pass_id,captured=_choose_window(state,lane,source_max,window_days)
        if start <= PROTECTED_LOWER_BOUND or end < start:
            raise SyncError("candidate window crossed the protected historical fence or is inverted")
        source_rows=_load(source_connection,SOURCE_SCHEMA,start,end) if end>start else []
        source_connection.commit(); source_open=False
        target_rows=_load(target_connection,TARGET_SCHEMA,start,end) if end>start else []
        audited=_load_v1_audit_timestamps(target_connection,start,end) if end>start else set()
        inserts,conflicts=_plan(source_rows,target_rows,audited)
        conflicts=list({x["conflict_key"]:x for x in conflicts}.values())
        conflicts.sort(key=lambda x:(x["dateTime"],x["reason_code"],x["source_row_sha256"],x["target_row_sha256"]))
        batch=inserts[:batch_size]; remaining=inserts[len(batch):]
        cycle_id=hashlib.sha256(f"{lane}:{pass_id}:{start}:{end}:{digest(source_rows)}:{uuid.uuid4()}".encode()).hexdigest()
        batch_id=f"gw3000-continuous-v2-{lane.lower()}-{cycle_id}"
        source_hash,conflict_hash=digest(source_rows),digest(conflicts)
        # Re-read the locked cursor marker after planning.
        fresh=_window_state(cur,lane,window_days)
        fresh_marker=int(fresh["watermark"]) if lane=="FAST" else int(fresh["window_start"])
        if fresh_marker != marker or fresh["last_cycle_id"] != state["last_cycle_id"]:
            raise SyncError("lane cursor changed during planning; retry from a fresh snapshot")
        prior=_snapshot_ledger_rows(cur,[x["conflict_key"] for x in conflicts])
        for item in conflicts:
            if item["conflict_key"] in prior:
                cur.execute(f"UPDATE `{TARGET_SCHEMA}`.`{LEDGER}` SET last_seen_utc=UTC_TIMESTAMP(6),last_seen_cycle_id=%s,observations=observations+1 WHERE conflict_key=%s",
                            (cycle_id,item["conflict_key"]))
                if cur.rowcount != 1: raise SyncError("conflict observation update mismatch")
            else:
                cur.execute(f"""INSERT INTO `{TARGET_SCHEMA}`.`{LEDGER}`
                  (sync_name,conflict_key,dateTime,reason_code,source_row_sha256,target_row_sha256,last_seen_cycle_id,
                   source_row_json,target_row_json,first_seen_utc,last_seen_utc,observations)
                  VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6),UTC_TIMESTAMP(6),1)""",
                  (SYNC_NAME,item["conflict_key"],item["dateTime"],item["reason_code"],item["source_row_sha256"],item["target_row_sha256"],cycle_id,item["source_row_json"],item["target_row_json"]))
        _verify_ledger_rows(cur,conflicts,prior,cycle_id)
        for row in batch:
            cur.execute(f"CALL `{TARGET_SCHEMA}`.`gw3000_insert_split_v2`(%s)",(row["dateTime"],))
            while cur.nextset(): pass
            cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{AUDIT}` (batch_id,dateTime,source_schema,target_schema,source_row_sha256,row_json,created_utc) VALUES (%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))",
                        (batch_id,row["dateTime"],SOURCE_SCHEMA,TARGET_SCHEMA,_row_hash(row),canonical(row)))
        post_hash=_verify_precommit(cur,batch)
        cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{VERIFY}` (batch_id,row_count,source_payload_sha256,verified_target_postimage_sha256,verified_utc) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(6))",
                    (batch_id,len(batch),digest(batch),post_hash))
        complete=not remaining
        if lane=="FAST":
            next_marker=(end-1 if complete else int(batch[-1]["dateTime"])) if batch else (end-1 if complete else marker)
            new_pending_start=None if complete else start
            new_pending_end=None if complete else end
            cur.execute(f"UPDATE `{TARGET_SCHEMA}`.`{CURSOR}` SET watermark=%s,last_cycle_id=%s,pending_start=%s,pending_end=%s,updated_utc=UTC_TIMESTAMP(6) WHERE sync_name=%s AND watermark=%s",
                        (next_marker,cycle_id,new_pending_start,new_pending_end,SYNC_NAME,marker))
        else:
            if not complete:
                new_start,new_end,new_pass,new_upper=start,end,pass_id,captured
                next_marker=marker
            elif end >= captured:
                new_start,new_end,new_pass,new_upper=PROTECTED_LOWER_BOUND+1,None,None,None
                next_marker=new_start
            else:
                new_start=end; new_end=min(end+window_days*86_400,captured); new_pass=pass_id; new_upper=captured
                next_marker=new_start
            cur.execute(f"""UPDATE `{TARGET_SCHEMA}`.`{HISTORY_CURSOR}` SET pass_id=%s,window_start=%s,window_end=%s,captured_upper=%s,
                   completed_pass_id=IF(%s IS NULL AND %s >= %s,%s,completed_pass_id),
                   completed_pass_utc=IF(%s IS NULL AND %s >= %s,UTC_TIMESTAMP(6),completed_pass_utc),
                   last_cycle_id=%s,updated_utc=UTC_TIMESTAMP(6) WHERE sync_name=%s AND window_start=%s AND last_cycle_id <=> %s""",
                (new_pass,new_start,new_end,new_upper,new_pass,end,captured,pass_id,new_pass,end,captured,cycle_id,HISTORY_SYNC_NAME,marker,state["last_cycle_id"]))
        if cur.rowcount != 1: raise SyncError("lane cursor compare-and-swap failed")
        duration_ms=max(0,int((__import__("time").monotonic()-t0)*1000))
        import resource
        peak_rss_bytes=int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024)
        next_for_validation=next_marker
        cur.execute(f"""INSERT INTO `{TARGET_SCHEMA}`.`{CYCLE}`
          (cycle_id,batch_id,sync_name,lane,pass_id,window_start,window_end,captured_upper,previous_cursor,next_cursor,
           source_snapshot_sha256,conflict_set_sha256,inserted_count,conflict_count,duration_ms,peak_rss_bytes,created_utc)
          VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,UTC_TIMESTAMP(6))""",
          (cycle_id,batch_id,HISTORY_SYNC_NAME if lane=="HISTORY" else SYNC_NAME,lane,pass_id,start,end,captured,marker,next_for_validation,
           source_hash,conflict_hash,len(batch),len(conflicts),duration_ms,peak_rss_bytes))
        for item in conflicts:
            cur.execute(f"INSERT INTO `{TARGET_SCHEMA}`.`{CYCLE_CONFLICT}` (cycle_id,conflict_key,source_row_sha256,target_row_sha256,recorded_utc) VALUES (%s,%s,%s,%s,UTC_TIMESTAMP(6))", (cycle_id,item["conflict_key"],item["source_row_sha256"],item["target_row_sha256"]))
        # All evidence and cursor postimages are read back before this transaction commits.
        _validate_last_cycle(cur,next_for_validation,cycle_id,HISTORY_SYNC_NAME if lane=="HISTORY" else SYNC_NAME)
        target_connection.commit()
        return {"cycle_id":cycle_id,"batch_id":batch_id,"lane":lane,"pass_id":pass_id,
                "window_start":start,"window_end_exclusive":end,"captured_upper":captured,
                "cursor":next_for_validation,"window_complete":complete,"history_pass_completed":bool(lane=="HISTORY" and complete and end>=captured),"inserted":len(batch),
                "source_only_backlog":len(remaining),"conflicts_recorded":len(conflicts),
                "duration_ms":duration_ms,"peak_rss_bytes":peak_rss_bytes,
                "source_rows_examined":len(source_rows),"transaction_conflicts":len(conflicts),
                "source_snapshot_sha256":source_hash,"conflict_set_sha256":conflict_hash,
                "target_postimage_sha256":post_hash,"status":"CONFLICTS_RECORDED" if conflicts else "OK"}
    except Exception:
        if source_open:
            try: source_connection.rollback()
            except Exception: pass
        try: target_connection.rollback()
        except Exception: pass
        raise
    finally:
        try: lock_cur.execute("SELECT RELEASE_LOCK(%s)",(WRITER_LOCK_NAME,))
        except Exception: pass
        try: lock_cur.close()
        except Exception: pass
        if cur is not None:
            try: cur.close()
            except Exception: pass


def run_history_cycle(source_connection: Any, target_connection: Any, **kwargs) -> dict[str, Any]:
    return run_cycle(source_connection,target_connection,lane="HISTORY",**kwargs)


def monitoring_snapshot(source_connection: Any, target_connection: Any,
                        reconcile_paths: tuple[str, ...] = (), state_path: str | None = None) -> dict[str, Any]:
    """Read-only aggregate monitor; never fetches timestamp lists or row payloads."""
    cur=target_connection.cursor()
    try:
        cur.execute(f"SELECT watermark,updated_utc,pending_start,pending_end FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE sync_name=%s",(SYNC_NAME,)); fast=cur.fetchone()
        cur.execute(f"SELECT pass_id,window_start,window_end,captured_upper,completed_pass_id,completed_pass_utc,updated_utc FROM `{TARGET_SCHEMA}`.`{HISTORY_CURSOR}` WHERE sync_name=%s",(HISTORY_SYNC_NAME,)); hist=cur.fetchone()
        cur.execute(f"SELECT COUNT(*) n FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE resolution_status='OPEN'"); open_count=int(cur.fetchone()["n"])
        cur.execute(f"SELECT MIN(first_seen_utc) v FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE resolution_status='OPEN'"); oldest=cur.fetchone()["v"]
        cur.execute(f"SELECT COUNT(*) n FROM `{SOURCE_SCHEMA}`.`archive` s LEFT JOIN `{TARGET_SCHEMA}`.`archive` t ON t.dateTime=s.dateTime WHERE s.dateTime>%s AND t.dateTime IS NULL",(PROTECTED_LOWER_BOUND,)); backlog=int(cur.fetchone()["n"])
        cur.execute(f"SELECT MAX(created_utc) v FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE batch_id LIKE 'gw3000-continuous-v2-%'"); inserted=cur.fetchone()["v"]
        cur.execute(f"SELECT MAX(created_utc) v,MAX(duration_ms) max_ms,MAX(peak_rss_bytes) max_rss,COUNT(*) n FROM `{TARGET_SCHEMA}`.`{CYCLE}`"); cyc=cur.fetchone()
        cur.execute(f"SELECT MAX(created_utc) v FROM `{TARGET_SCHEMA}`.`{CYCLE}` WHERE lane='HISTORY' AND window_end>=captured_upper"); full_pass=cur.fetchone()["v"]
    finally: cur.close()
    source_max_cur=source_connection.cursor()
    try:
        source_max_cur.execute(f"SELECT MAX(dateTime) m FROM `{SOURCE_SCHEMA}`.`archive`"); source_max=source_max_cur.fetchone()["m"]
    finally: source_max_cur.close()
    now=datetime.now(timezone.utc)
    fast_age=(now-fast["updated_utc"].replace(tzinfo=timezone.utc)).total_seconds() if fast and fast["updated_utc"] else None
    current_start=int(hist["window_start"]) if hist else PROTECTED_LOWER_BOUND+1
    current_upper=int(hist["captured_upper"]) if hist and hist["captured_upper"] else max(PROTECTED_LOWER_BOUND+1,int(source_max or PROTECTED_LOWER_BOUND)+1)
    span=max(1,current_upper-(PROTECTED_LOWER_BOUND+1))
    percent=(min(100.0,max(0.0,100.0*(current_start-(PROTECTED_LOWER_BOUND+1))/span)) if hist and hist["pass_id"] else (100.0 if hist and hist["completed_pass_utc"] else 0.0))
    reconcile={}; rec_times=[]
    for raw in reconcile_paths:
        path=Path(raw)
        try:
            data=json.loads(path.read_text(encoding="utf-8")); stamp=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat()
            reconcile[path.stem]={"updated":stamp,"status":data.get("status") or data.get("result")};rec_times.append(stamp)
        except FileNotFoundError: reconcile[path.stem]={"status":"NO_LOCAL_EVIDENCE"}
        except (OSError,ValueError,TypeError): reconcile[path.stem]={"status":"UNREADABLE_EVIDENCE"}
    failures={"count":0,"last_reason":None,"last_failure_utc":None}
    if state_path:
        try: failures=json.loads(Path(state_path).read_text(encoding="utf-8"))
        except (OSError,ValueError,TypeError): failures={"count":0,"last_reason":"HEALTH_STATE_UNREADABLE","last_failure_utc":None}
    fmt=lambda x:x.isoformat() if hasattr(x,"isoformat") else x
    return {"observed_utc":now.isoformat(),"source_only_backlog":backlog,"source_max":source_max,
            "fast_cursor":int(fast["watermark"]),"fast_cursor_age_seconds":fast_age,
            "fast_pending_window":[fast["pending_start"],fast["pending_end"]],
            "history_pass_id":hist["pass_id"],"history_window":[hist["window_start"],hist["window_end"]],
            "history_captured_upper":hist["captured_upper"],"history_pass_percent":round(percent,3),
            "last_completed_history_pass_id":hist["completed_pass_id"],"last_completed_history_pass_utc":fmt(hist["completed_pass_utc"]),
            "open_conflicts":open_count,"oldest_open_conflict_utc":fmt(oldest),"last_successful_insert_utc":fmt(inserted),
            "last_cycle_utc":fmt(cyc["v"]),"max_cycle_ms":cyc["max_ms"],"max_cycle_rss_bytes":cyc["max_rss"],
            "cycles_recorded":cyc["n"],"failures":failures,"last_reconciliation_utc":max(rec_times) if rec_times else None,
            "reconciliations":reconcile}
