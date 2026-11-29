"""Read-only verification of v1 and v2 archive evidence, without rewriting either."""
from __future__ import annotations

import json
from collections import Counter
from typing import Any

from .archive_sync import ARCHIVE_FIELDS, PROTECTED_LOWER_BOUND, SyncError
from .archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, _db_values_equal, _fetch_dicts
from .archive_sync_split import (
    AUDIT, CYCLE, CURSOR, LEDGER, VERIFY, SYNC_NAME, _conflict, _fields,
    _load, _prepare_session, _require_innodb, _validate_last_cycle, digest,
)

V1_AUDIT = "archive_sync_audit"
V1_VERIFY = "archive_sync_verification"
DAY = 86400


def _query(conn: Any, sql: str, params: tuple = ()) -> list[dict]:
    cur = conn.cursor()
    try:
        cur.execute(sql, params)
        return _fetch_dicts(cur)
    finally:
        cur.close()


def _batch(conn: Any, version: int, ident: str) -> set[int]:
    """Verify the entire batch, even if only one timestamp is in the requested window."""
    audit, key = (V1_AUDIT, "batch_id") if version == 1 else (AUDIT, "cycle_id")
    evidence = _query(conn, f"SELECT dateTime,source_row_sha256,row_json FROM `{TARGET_SCHEMA}`.`{audit}` WHERE `{key}`=%s ORDER BY dateTime", (ident,))
    if not 1 <= len(evidence) <= 100:
        raise SyncError("unexpected or missing evidence batch size")
    timestamps = [int(row["dateTime"]) for row in evidence]
    if len(set(timestamps)) != len(timestamps) or min(timestamps) <= PROTECTED_LOWER_BOUND:
        raise SyncError("duplicate or protected evidence timestamp")
    marks = ",".join(["%s"] * len(timestamps))
    actual = _query(conn, f"SELECT {_fields()} FROM `{TARGET_SCHEMA}`.archive WHERE dateTime IN ({marks}) ORDER BY dateTime", tuple(timestamps))
    if [int(row["dateTime"]) for row in actual] != timestamps:
        raise SyncError("audit evidence references missing target rows")
    expected = []
    for row, live in zip(evidence, actual):
        payload = row["row_json"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        if not isinstance(payload, dict) or set(payload) != ARCHIVE_FIELDS:
            raise SyncError("audit row schema mismatch")
        if payload["dateTime"] != row["dateTime"] or digest(payload) != row["source_row_sha256"]:
            raise SyncError("audit row identity/hash mismatch")
        if any(not _db_values_equal(payload[k], live[k]) for k in ARCHIVE_FIELDS):
            raise SyncError("target differs from immutable audit row")
        expected.append(payload)
    if version == 1:
        verify = _query(conn, f"SELECT row_count,source_payload_sha256,verified_target_postimage_sha256 FROM `{TARGET_SCHEMA}`.`{V1_VERIFY}` WHERE batch_id=%s", (ident,))
        if (len(verify) != 1 or int(verify[0]["row_count"]) != len(expected)
                or verify[0]["source_payload_sha256"] != digest(expected)
                or verify[0]["verified_target_postimage_sha256"] != digest(actual)):
            raise SyncError("v1 batch verification mismatch")
    else:
        verify = _query(conn, f"SELECT inserted_count,source_snapshot_sha256,conflict_set_sha256,target_postimage_sha256 FROM `{TARGET_SCHEMA}`.`{VERIFY}` WHERE cycle_id=%s", (ident,))
        cycle = _query(conn, f"SELECT inserted_count,source_snapshot_sha256,conflict_set_sha256 FROM `{TARGET_SCHEMA}`.`{CYCLE}` WHERE cycle_id=%s AND sync_name=%s", (ident, SYNC_NAME))
        if (len(verify) != 1 or len(cycle) != 1
                or int(verify[0]["inserted_count"]) != len(expected)
                or any(verify[0][k] != cycle[0][k] for k in ("inserted_count", "source_snapshot_sha256", "conflict_set_sha256"))
                or verify[0]["target_postimage_sha256"] != digest(actual)):
            raise SyncError("v2 cycle verification mismatch")
    return set(timestamps)


def reconcile(source: Any, target: Any, *, start: int, end: int) -> dict:
    """Both audit generations must exist; no missing-table fallback to apparent PASS.

    Full batches are verified once; archive comparison uses bounded daily windows.
    The two DB sessions have separate consistent snapshots, not a distributed snapshot.
    All discrepancies remain visible; recorded conflicts do not become approved data.
    """
    if not PROTECTED_LOWER_BOUND < start < end:
        raise SyncError("reconcile interval is outside protected scope")
    _prepare_session(source, readonly=True)
    _prepare_session(target, readonly=True)
    source.begin()
    target.begin()
    try:
        _require_innodb(source, SOURCE_SCHEMA, ("archive",))
        _require_innodb(target, TARGET_SCHEMA, ("archive", V1_AUDIT, V1_VERIFY, CURSOR, LEDGER, AUDIT, VERIFY, CYCLE))
        cursor = _query(target, f"SELECT watermark,last_cycle_id FROM `{TARGET_SCHEMA}`.`{CURSOR}` WHERE sync_name=%s", (SYNC_NAME,))
        if len(cursor) != 1:
            raise SyncError("v2 cursor unavailable")
        cur = target.cursor()
        try:
            _validate_last_cycle(cur, int(cursor[0]["watermark"]), cursor[0]["last_cycle_id"])
        finally:
            cur.close()
        counts = Counter()
        verified: dict[tuple[int, str], set[int]] = {}
        bad: set[tuple[int, str]] = set()
        for lo in range(start, end, DAY):
            hi = min(end, lo + DAY)
            src = {r["dateTime"]: r for r in _load(source, SOURCE_SCHEMA, lo, hi)}
            tgt = {r["dateTime"]: r for r in _load(target, TARGET_SCHEMA, lo, hi)}
            counts["source_rows"] += len(src)
            counts["target_rows"] += len(tgt)
            evidence: dict[int, list[tuple[int, str]]] = {}
            for version, table, key in ((1, V1_AUDIT, "batch_id"), (2, AUDIT, "cycle_id")):
                for row in _query(target, f"SELECT dateTime,`{key}` AS ident FROM `{TARGET_SCHEMA}`.`{table}` WHERE dateTime >= %s AND dateTime < %s", (lo, hi)):
                    evidence.setdefault(row["dateTime"], []).append((version, row["ident"]))
            for ts, row in tgt.items():
                refs = evidence.get(ts, [])
                if len(refs) != 1:
                    counts["missing_or_duplicate_audit"] += 1
                else:
                    key = refs[0]
                    if key not in verified and key not in bad:
                        try:
                            verified[key] = _batch(target, *key)
                        except (SyncError, ValueError, TypeError, KeyError):
                            bad.add(key)
                    if key in bad or ts not in verified[key]:
                        counts["invalid_audit"] += 1
                    else:
                        counts[f"verified_v{key[0]}_rows"] += 1
                if ts not in src:
                    counts["target_only"] += 1
                    continue
                differing = sorted(k for k in ARCHIVE_FIELDS if not _db_values_equal(src[ts][k], row[k]))
                if differing:
                    counts["source_target_differences"] += 1
                    item = _conflict(ts, "EXISTING_TARGET_DIFFERS:" + ",".join(differing), src[ts], row)
                    ledger = _query(target, f"SELECT source_row_sha256,target_row_sha256,source_row_json,target_row_json,approval_status,resolution_status FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE conflict_key=%s", (item["conflict_key"],))
                    if (len(ledger) == 1
                            and ledger[0]["source_row_sha256"] == item["source_row_sha256"]
                            and ledger[0]["target_row_sha256"] == item["target_row_sha256"]
                            and ledger[0]["source_row_json"] == item["source_row_json"]
                            and ledger[0]["target_row_json"] == item["target_row_json"]):
                        counts["recorded_differences"] += 1
                    else:
                        counts["unrecorded_differences"] += 1
            counts["source_only"] += len(src.keys() - tgt.keys())
            counts["orphan_audit"] += len(evidence.keys() - tgt.keys())
        counts["invalid_batches"] = len(bad)
        open_conflicts = _query(target, f"SELECT COUNT(*) AS n FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE resolution_status='OPEN'")
        counts["open_conflicts"] = int(open_conflicts[0]["n"])
        review = any(counts[k] for k in ("missing_or_duplicate_audit", "invalid_audit", "source_target_differences", "target_only", "source_only", "orphan_audit", "open_conflicts"))
        return {"status": "REVIEW_REQUIRED" if review else "PASS", "start_inclusive": start, "end_exclusive": end,
                "counts": dict(counts), "snapshot_policy": "separate read-only repeatable-read sessions"}
    finally:
        source.rollback()
        target.rollback()
