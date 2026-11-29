#!/usr/bin/env python3
"""Independently validate exported archive operations, audit links, and hashes."""
from __future__ import annotations

import csv
import importlib.util
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("diff_builder", ROOT / "scripts" / "build_current_migration_diff.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def pages(path: Path):
    for line in path.open(encoding="utf-8"):
        item = json.loads(line)
        yield from (item["rows"] if isinstance(item, dict) else item)


def run() -> dict:
    errors = []
    summary = json.loads((ROOT / "MIGRATION_DIFF_STATUS.json").read_text())
    columns = set(json.loads((ROOT / "reconstruction_schema_columns.json").read_text()))
    if len(columns) != 80:
        errors.append(f"schema column count is {len(columns)}, expected 80")
    if any(name not in columns for name in ("dateTime", "usUnits", "interval")):
        errors.append("archive schema is missing dateTime/usUnits/interval")

    rows = list(csv.DictReader((ROOT / "MIGRATION_DIFF.csv").open(encoding="utf-8", newline="")))
    by_key = {}
    operation_counts = Counter()
    field_counts = Counter()
    batch_counts = Counter()
    protected_counts = Counter()
    for index, row in enumerate(rows):
        key = (int(row["dateTime"]), row["variable"])
        if key in by_key:
            errors.append(f"duplicate diff operation {key}")
        by_key[key] = row
        if int(row["dateTime"]) > builder.WATERMARK:
            errors.append(f"operation above fixed dateTime watermark: {key}")
        if builder.local_protected(key[0]) != row["protected_period"]:
            errors.append(f"protected period label does not match timestamp: {key}")
        operation_counts[row["operation_type"]] += 1
        group_set = set(filter(None, row["classification_groups"].split(";")))
        batch_counts.update(group_set)
        if row["protected_period"]:
            protected_counts[row["protected_period"]] += 1
        if row["operation_type"] == "INSERT":
            try:
                full = json.loads(row["full_row_json"])
                if set(full) != columns:
                    errors.append(f"insert row does not match 80-column schema: {key}")
                if int(full["dateTime"]) != key[0]:
                    errors.append(f"insert row dateTime mismatch: {key}")
                digest = builder.sha(builder.row_canonical(full))
                if digest != row["full_row_hash"] or digest != row["proposed_value_hash"]:
                    errors.append(f"insert row hash mismatch: {key}")
                if row["expected_old_state"] != "ROW_ABSENT":
                    errors.append(f"insert old-state is not ROW_ABSENT: {key}")
            except Exception as exc:
                errors.append(f"invalid insert payload {key}: {exc}")
        else:
            field_counts[row["variable"]] += 1
            old = json.loads(row["production_value"])
            new = json.loads(row["reconstruction_value"])
            if not builder.same(old, new):
                expected_type = "INVALIDATE" if old is not None and new is None else "NULL_FILL" if old is None and new is not None else "UPDATE"
                if row["operation_type"] != expected_type:
                    errors.append(f"wrong operation type at {key}")
            else:
                errors.append(f"no actual value change at {key}")
            if builder.sha({"dateTime": key[0], "variable": key[1], "value": builder.canon_scalar(old)}) != row["expected_old_hash"]:
                errors.append(f"expected-old hash mismatch at {key}")
            if builder.sha({"dateTime": key[0], "variable": key[1], "value": builder.canon_scalar(new)}) != row["proposed_value_hash"]:
                errors.append(f"new-value hash mismatch at {key}")

    source_changes = list(pages(ROOT / "source_diff_rows.jsonl"))
    expected_ops = {}
    touched_times = set()
    for source in source_changes:
        dt = int(source["dateTime"])
        touched_times.add(dt)
        for variable in builder.VARIABLES:
            old, new = source[f"prod_{variable}"], source[f"recon_{variable}"]
            if not builder.same(old, new):
                expected_ops[(dt, variable)] = (old, new)
    if len(source_changes) != 80179 or len(touched_times) != 80179:
        errors.append(f"field-diff timestamp source count/uniqueness is {len(source_changes)}/{len(touched_times)}, expected 80179")
    if set(expected_ops) != {k for k in by_key if k[1] != "__ARCHIVE_ROW__"}:
        errors.append("CSV field-operation keyset differs from source page export")
    for key, (old, new) in expected_ops.items():
        record = by_key.get(key)
        if record is None:
            continue
        if not builder.same(json.loads(record["production_value"]), old) or not builder.same(json.loads(record["reconstruction_value"]), new):
            errors.append(f"CSV values differ from source export at {key}")

    missing = list(pages(ROOT / "source_missing_rows.jsonl"))
    missing_by_time = {int(row["dateTime"]): row for row in missing}
    if len(missing) != 10399 or len(missing_by_time) != 10399:
        errors.append(f"full-row insert export count/uniqueness is {len(missing)}/{len(missing_by_time)}, expected 10399")
    if set(missing_by_time) != {dt for dt, variable in by_key if variable == "__ARCHIVE_ROW__"}:
        errors.append("CSV insert keyset differs from complete source-row export")

    audit = list(pages(ROOT / "audit_by_id.jsonl"))
    audit_ids = [int(event["id"]) for event in audit]
    audit_map = defaultdict(list)
    for event in audit:
        audit_map[(int(event["target_time"]), event["variable"])].append(event)
    if len(audit) != 113094 or len(set(audit_ids)) != 113094 or min(audit_ids) != 1 or max(audit_ids) != 135447:
        errors.append("audit event export is incomplete or has duplicate IDs")
    mismatch_keys = set()
    for key, (old, current) in expected_ops.items():
        record = by_key[key]
        events = sorted(audit_map.get(key, []), key=lambda event: int(event["id"]))
        if not events:
            errors.append(f"missing audit link at {key}")
            continue
        latest = events[-1]
        if int(record["audit_event_id"]) != int(latest["id"]):
            errors.append(f"diff does not point to latest audit event at {key}")
        state_value = latest["new_value"] if latest["state"] == "applied" else latest["old_value"] if latest["state"] == "reverted" else object()
        matches = builder.same(state_value, current)
        if (record["audit_state_matches_current_reconstruction"] == "true") != matches:
            errors.append(f"audit/current reconstruction reconciliation flag is wrong at {key}")
        if not matches:
            mismatch_keys.add(key)
    declared_mismatches = {(int(item["dateTime"]), item["variable"]) for item in summary["latest_event_vs_current_reconstruction_disagreements"]}
    if mismatch_keys != declared_mismatches or len(mismatch_keys) != 1497:
        errors.append(f"latest audit/current reconstruction mismatch count/manifest differs: {len(mismatch_keys)}")

    per_year = json.loads((ROOT / "archive_column_recheck_by_year.json").read_text())
    totals = Counter()
    joined_rows = 0
    for year in per_year:
        joined_rows += year["joined_rows"]
        totals.update(year["differences"])
    expected_column_diffs = {"outTemp": 47, "outHumidity": 20422, "rain": 2201, "rainRate": 59595}
    if joined_rows != 1685203:
        errors.append(f"yearly independent join aggregate has {joined_rows} rows")
    for name, value in totals.items():
        if name in expected_column_diffs:
            if value != expected_column_diffs[name]:
                errors.append(f"independent aggregate differs for {name}: {value}")
        elif value != 0:
            errors.append(f"unexpected difference in column {name}: {value}")
    if sum(expected_column_diffs.values()) != sum(field_counts.values()):
        errors.append("independent field counts differ from CSV operation count")

    checks = json.loads((ROOT / "source_value_checks.json").read_text())
    if len(checks) != 3:
        errors.append("expected exactly three direct-source rechecks")
    if operation_counts != Counter(summary["operation_counts"]):
        errors.append("operation type counts differ from summary")
    if dict(field_counts) != summary["field_counts"]:
        errors.append("field counts differ from summary")
    result = {
        "schema": "loucka-current-diff-validation-v1",
        "source_timestamp_rows": len(source_changes),
        "field_operation_rows": sum(field_counts.values()),
        "full_row_insert_operations": len(missing),
        "csv_operations": len(rows),
        "audit_events": len(audit),
        "audit_unique_ids": len(set(audit_ids)),
        "audit_current_state_disagreements": len(mismatch_keys),
        "field_counts": dict(field_counts),
        "operation_counts": dict(operation_counts),
        "all_non_target_columns_zero_diff": all(value == 0 for name, value in totals.items() if name not in expected_column_diffs),
        "direct_source_rows_requeried": len(checks),
        "validation_errors": errors,
        "validation_result": "VALIDATED" if not errors else "FAILED",
    }
    (ROOT / "MIGRATION_DIFF_VALIDATION.json").write_text(json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    if errors:
        raise SystemExit(json.dumps(result, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False))
    return result


if __name__ == "__main__":
    run()
