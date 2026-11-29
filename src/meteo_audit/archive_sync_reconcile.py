"""Memory-bounded read-only reconciliation for canonical v1/v2 archive evidence."""
from __future__ import annotations

import json
from typing import Any

from .archive_sync import ARCHIVE_FIELDS, PROTECTED_LOWER_BOUND
from .archive_sync_split import AUDIT, VERIFY, LEDGER, _fields, _load, _load_v1_audit_timestamps, _plan, canonical, digest
from .archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, _db_values_equal, _fetch_dicts

WINDOW_SECONDS = 7 * 86400


def reconcile_window(source: Any, target: Any, start: int, end: int) -> dict[str, Any]:
    if start <= PROTECTED_LOWER_BOUND or end <= start or end - start > WINDOW_SECONDS:
        raise ValueError("reconciliation window must be 1..7 days and above the protected fence")
    source_rows = _load(source, SOURCE_SCHEMA, start, end)
    target_rows = _load(target, TARGET_SCHEMA, start, end)
    target_by_ts = {int(r["dateTime"]): r for r in target_rows}
    errors: list[str] = []
    cur = target.cursor()
    try:
        cur.execute(f"SELECT batch_id,dateTime,source_row_sha256,row_json FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE dateTime >= %s AND dateTime < %s ORDER BY batch_id,dateTime", (start, end))
        audit = _fetch_dicts(cur)
        audited_timestamps = {int(row["dateTime"]) for row in audit}
        duplicates = sorted(ts for ts, n in __import__("collections").Counter(int(r["dateTime"]) for r in audit).items() if n != 1)
        if duplicates:
            errors.append(f"duplicate audit timestamps: {duplicates[:10]}")
        grouped: dict[str, list[dict[str, Any]]] = {}
        for row in audit:
            grouped.setdefault(str(row["batch_id"]), []).append(row)
            payload = row["row_json"]
            try:
                payload = json.loads(payload) if isinstance(payload, str) else dict(payload)
            except (TypeError, ValueError):
                errors.append(f"unreadable audit payload batch={row['batch_id']} timestamp={row['dateTime']}")
                continue
            ts = int(row["dateTime"])
            if set(payload) != ARCHIVE_FIELDS or int(payload.get("dateTime", -1)) != ts or digest(payload) != row["source_row_sha256"]:
                errors.append(f"audit payload/hash mismatch batch={row['batch_id']} timestamp={ts}")
                continue
            target_row = target_by_ts.get(ts)
            if target_row is None or any(not _db_values_equal(target_row[k], payload[k]) for k in ARCHIVE_FIELDS):
                errors.append(f"target postimage mismatch batch={row['batch_id']} timestamp={ts}")
        verified = 0
        # Batch cardinality is capped at 100 by the writer; materialize one batch at a time.
        for batch_id, entries in grouped.items():
            cur.execute(f"SELECT row_count,source_payload_sha256,verified_target_postimage_sha256 FROM `{TARGET_SCHEMA}`.`{VERIFY}` WHERE batch_id=%s", (batch_id,))
            v = cur.fetchone()
            if v is None:
                errors.append(f"missing verification batch={batch_id}")
                continue
            cur.execute(f"SELECT dateTime,source_row_sha256,row_json FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE batch_id=%s ORDER BY dateTime", (batch_id,))
            batch_rows = _fetch_dicts(cur)
            try:
                payloads = [json.loads(r["row_json"]) if isinstance(r["row_json"], str) else dict(r["row_json"]) for r in batch_rows]
            except (TypeError, ValueError):
                errors.append(f"unreadable batch payload batch={batch_id}")
                continue
            if (int(v["row_count"]) != len(batch_rows) or len(batch_rows) > 100 or
                    digest(payloads) != v["source_payload_sha256"]):
                errors.append(f"verification count/source digest mismatch batch={batch_id}")
                continue
            timestamps = [int(r["dateTime"]) for r in batch_rows]
            marks = ",".join(["%s"] * len(timestamps))
            cur.execute(f"SELECT {_fields()} FROM `{TARGET_SCHEMA}`.`archive` WHERE dateTime IN ({marks}) ORDER BY dateTime", tuple(timestamps))
            postimage = _fetch_dicts(cur)
            if len(postimage) != len(batch_rows) or digest(postimage) != v["verified_target_postimage_sha256"]:
                errors.append(f"verification target digest mismatch batch={batch_id}")
            else:
                verified += 1
        # Recompute window conflicts, then prove every conflict has its durable image.
        audited_ts = _load_v1_audit_timestamps(target, start, end)
        _inserts, planned_conflicts = _plan(source_rows, target_rows, audited_ts)
        planned_conflicts = list({x["conflict_key"]: x for x in planned_conflicts}.values())
        cur.execute(f"SELECT dateTime,approval_status,resolution_status FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE dateTime >= %s AND dateTime < %s", (start, end))
        ledger_rows = _fetch_dicts(cur)
        ledger_timestamps = {int(row["dateTime"]) for row in ledger_rows}
        ledger_found: dict[str, dict[str, Any]] = {}
        for offset in range(0, len(planned_conflicts), 500):
            keys = [x["conflict_key"] for x in planned_conflicts[offset:offset+500]]
            if not keys: continue
            marks = ",".join(["%s"]*len(keys))
            cur.execute(f"SELECT conflict_key,source_row_sha256,target_row_sha256,source_row_json,target_row_json FROM `{TARGET_SCHEMA}`.`{LEDGER}` WHERE conflict_key IN ({marks})", tuple(keys))
            ledger_found.update((r["conflict_key"], r) for r in _fetch_dicts(cur))
        unledgered = 0
        for expected in planned_conflicts:
            actual = ledger_found.get(expected["conflict_key"])
            if (actual is None or actual["source_row_sha256"] != expected["source_row_sha256"] or
                    actual["target_row_sha256"] != expected["target_row_sha256"] or
                    (actual["source_row_json"] if actual["source_row_json"] is None else canonical(json.loads(actual["source_row_json"]) if isinstance(actual["source_row_json"], str) else actual["source_row_json"])) != expected["source_row_json"] or
                    (actual["target_row_json"] if actual["target_row_json"] is None else canonical(json.loads(actual["target_row_json"]) if isinstance(actual["target_row_json"], str) else actual["target_row_json"])) != expected["target_row_json"]):
                errors.append(f"conflict ledger missing/content mismatch timestamp={expected['dateTime']} reason={expected['reason_code']}")
                unledgered += 1
        source_map = {int(r["dateTime"]): r for r in source_rows}
        mismatches = sum(1 for ts,srow in source_map.items() if ts in target_by_ts and any(not _db_values_equal(srow[k],target_by_ts[ts][k]) for k in ARCHIVE_FIELDS))
        target_only = sum(1 for ts in target_by_ts if ts not in source_map)
        target_without_evidence = sum(
            1 for ts in target_by_ts if ts not in audited_timestamps and ts not in ledger_timestamps
        )
        if target_without_evidence:
            errors.append(f"target rows without sync audit or conflict evidence: {target_without_evidence}")
        open_conflicts = [row for row in ledger_rows if row["resolution_status"] == "OPEN"]
        unresolved_count = len(open_conflicts)
        oldest_open_conflict = min((int(row["dateTime"]) for row in open_conflicts), default=None)
        source_only = sum(1 for ts in source_map if ts not in target_by_ts)
        cur.execute(f"SELECT COUNT(*) n FROM `{TARGET_SCHEMA}`.`{AUDIT}` WHERE dateTime >= %s AND dateTime < %s", (start,end))
        audit_count = int(cur.fetchone()["n"])
        cur.execute(f"SELECT COUNT(*) n FROM `{TARGET_SCHEMA}`.`{AUDIT}` a LEFT JOIN `{TARGET_SCHEMA}`.`{VERIFY}` v ON v.batch_id=a.batch_id WHERE a.dateTime >= %s AND a.dateTime < %s AND a.batch_id LIKE 'gw3000-continuous-%%' AND v.batch_id IS NULL", (start,end))
        weekly_unverified = int(cur.fetchone()["n"])
    finally:
        cur.close()
    integrity_status = "PASS" if not errors and not weekly_unverified else "FAIL"
    return {"start": start, "end_exclusive": end, "source_rows": len(source_rows),
            "target_rows": len(target_rows), "audit_rows": audit_count,
            "verified_batches": verified, "weekly_unverified_v2_compatible_rows": weekly_unverified,
            "source_target_mismatches": mismatches, "target_only_rows": target_only,
            "target_rows_without_sync_evidence": target_without_evidence,
            "source_only_backlog": source_only,
            "detected_conflicts": len(planned_conflicts), "unledgered_conflicts": unledgered,
            "unresolved_conflicts": unresolved_count, "oldest_unresolved_conflict_dateTime": oldest_open_conflict,
            "backlog_status": "PENDING" if source_only else "CLEAR",
            "integrity_status": integrity_status,
            "conflict_status": "OPEN" if unresolved_count else "CLEAR",
            "errors": errors[:20], "error_count": len(errors),
            # `status` reports evidence integrity only. Conflict resolution is
            # independently reported and an integrity PASS never approves it.
            "status": integrity_status}


def reconcile_full(source: Any, target: Any, start: int = PROTECTED_LOWER_BOUND + 1,
                   end: int | None = None, window_days: int = 7) -> dict[str, Any]:
    if not 1 <= window_days <= 7:
        raise ValueError("window_days must be 1..7")
    if end is None:
        src_cur = source.cursor(); dst_cur = target.cursor()
        try:
            src_cur.execute(f"SELECT MAX(dateTime) m FROM `{SOURCE_SCHEMA}`.`archive`")
            dst_cur.execute(f"SELECT MAX(dateTime) m FROM `{TARGET_SCHEMA}`.`archive`")
            end = max(int(src_cur.fetchone()["m"] or start - 1), int(dst_cur.fetchone()["m"] or start - 1)) + 1
        finally:
            src_cur.close(); dst_cur.close()
    counters = {"windows": 0, "source_rows": 0, "target_rows": 0, "audit_rows": 0,
                "verified_batches": 0, "source_target_mismatches": 0, "target_only_rows": 0,
                "detected_conflicts": 0, "unledgered_conflicts": 0, "error_count": 0,
                "weekly_unverified_v2_compatible_rows": 0}
    counters.update({"target_rows_without_sync_evidence": 0, "source_only_backlog": 0,
                     "unresolved_conflicts": 0})
    first_errors: list[str] = []
    window = window_days * 86400
    cursor = start
    while cursor < end:
        upper = min(cursor + window, end)
        report = reconcile_window(source, target, cursor, upper)
        counters["windows"] += 1
        for key in counters:
            if key != "windows": counters[key] += int(report.get(key, 0))
        if len(first_errors) < 20:
            first_errors.extend(report["errors"][:20-len(first_errors)])
        cursor = upper
    integrity_status = "PASS" if counters["error_count"] == 0 and counters["weekly_unverified_v2_compatible_rows"] == 0 else "FAIL"
    return {**counters, "start": start, "end_exclusive": end, "errors": first_errors,
            "backlog_status": "PENDING" if counters["source_only_backlog"] else "CLEAR",
            "integrity_status": integrity_status,
            "conflict_status": "OPEN" if counters["unresolved_conflicts"] else "CLEAR",
            "status": integrity_status}
