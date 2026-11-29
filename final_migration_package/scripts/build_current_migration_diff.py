#!/usr/bin/env python3
"""Build the row-level archive diff from immutable, checkpointed MCP exports."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WATERMARK = 1794907800
AUDIT_MAX_ID = 135447
LOCAL = ZoneInfo("Europe/Prague")
VARIABLES = ("outTemp", "outHumidity", "rain", "rainRate")


def load_pages(name: str):
    for line in (ROOT / name).open(encoding="utf-8"):
        page = json.loads(line)
        yield from (page["rows"] if isinstance(page, dict) else page)


def canon_scalar(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean", "value": value}
    if isinstance(value, (int, float, Decimal)):
        try:
            number = Decimal(str(value))
        except InvalidOperation as exc:
            raise ValueError(f"invalid numeric value {value!r}") from exc
        if not number.is_finite():
            raise ValueError(f"nonfinite numeric value {value!r}")
        normalized = "0" if number == 0 else format(number.normalize(), "f")
        return {"type": "number", "value": normalized}
    return {"type": "string", "value": str(value)}


def canonical_bytes(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(value) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def same(a, b) -> bool:
    return canon_scalar(a) == canon_scalar(b)


def local_protected(dt: int) -> str:
    local_dt = datetime.fromtimestamp(int(dt), LOCAL)
    if local_dt.year == 2018 and local_dt.month <= 3:
        return "Q1_2018_EUROPE_PRAGUE"
    if local_dt.year == 2021:
        return "YEAR_2021_EUROPE_PRAGUE"
    return ""


def row_canonical(row: dict):
    return {key: canon_scalar(row[key]) for key in sorted(row)}


def main() -> None:
    batches = {b["batch_id"]: b for b in json.loads((ROOT / "reconstruction_batches.json").read_text())}
    source_checks = {(int(check["dateTime"]), check["variable"]): check for check in json.loads((ROOT / "source_value_checks.json").read_text())}
    audits: dict[tuple[int, str], list[dict]] = defaultdict(list)
    audits_by_time: dict[int, list[dict]] = defaultdict(list)
    audit_n = 0
    audit_states = Counter()
    for event in load_pages("audit_by_id.jsonl"):
        audit_n += 1
        if int(event["id"]) > AUDIT_MAX_ID:
            continue
        audits[(int(event["target_time"]), event["variable"])].append(event)
        audits_by_time[int(event["target_time"])].append(event)
        audit_states[event["state"]] += 1
    for values in audits.values():
        values.sort(key=lambda event: int(event["id"]))

    candidate_map: dict[tuple[int, str], list[dict]] = defaultdict(list)
    candidate_n = 0
    for item in load_pages("reconstruction_candidates.jsonl"):
        candidate_n += 1
        candidate_map[(int(item["target_time"]), item["variable"])].append(item)

    summary = {
        "schema": "loucka-current-migration-diff-v2",
        "snapshot": {
            "dateTime_inclusive_watermark_utc": WATERMARK,
            "watermark_iso_utc": datetime.fromtimestamp(WATERMARK, timezone.utc).isoformat(),
            "production_rows": 1685203,
            "reconstruction_rows": 1695602,
            "production_only_rows": 0,
            "reconstruction_only_rows": 10399,
            "audit_max_id_inclusive": AUDIT_MAX_ID,
            "audit_row_count": audit_n,
            "audit_state_counts": dict(audit_states),
            "candidate_rows": candidate_n,
            "batch_rows": len(batches),
            "timezone_for_protection": "Europe/Prague",
            "source_of_snapshot": "Weather MCP read-only SELECT; archive time cutoff freezes append-only live rows",
        },
        "canonical_hash": "SHA-256 of UTF-8 JSON, ensure_ascii=false, sort_keys=true, separators=(',',':'), allow_nan=false; scalar numbers are decimal-normalized typed strings; NULL is type-tagged.",
        "operation_counts": Counter(),
        "field_counts": Counter(),
        "batch_counts": Counter(),
        "risk_counts": Counter(),
        "audit_state_reconciliation": Counter(),
        "latest_event_vs_current_reconstruction_disagreements": [],
        "unmatched_audit_event_count": 0,
        "missing_row_year_counts": Counter(),
        "missing_row_protected_counts": Counter(),
        "missing_row_audit_coverage": Counter(),
    }
    counts = summary["operation_counts"]
    field_counts = summary["field_counts"]
    batch_counts = summary["batch_counts"]
    risk_counts = summary["risk_counts"]
    audit_recon = summary["audit_state_reconciliation"]

    columns = [
        "dateTime", "dateTime_utc", "dateTime_europe_prague", "variable", "production_value",
        "reconstruction_value", "operation_type", "source_database", "source_time", "source_value",
        "provenance_category", "evidence_kind", "audit_event_id", "audit_batch_key", "audit_state",
        "audit_created_at", "audit_applied_at", "audit_old_value", "audit_new_value", "audit_reason",
        "candidate_batch_id", "candidate_rule", "candidate_reason", "risk_category", "approval_batch_id",
        "candidate_batch_state", "audit_batch_state", "classification_groups",
        "source_value_verification_status", "source_row_units", "source_row_interval", "source_row_hash",
        "expected_old_state", "expected_old_hash", "proposed_value_hash", "audit_state_matches_current_reconstruction",
        "protected_period", "technical_test_eligibility", "production_approval_status", "full_row_json",
        "full_row_hash", "audit_event_refs",
    ]
    csv_path = ROOT / "MIGRATION_DIFF.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=columns)
        writer.writeheader()

        for row in load_pages("source_diff_rows.jsonl"):
            dt = int(row["dateTime"])
            protected = local_protected(dt)
            local_iso = datetime.fromtimestamp(dt, LOCAL).isoformat()
            for variable in VARIABLES:
                prod_value = row[f"prod_{variable}"]
                recon_value = row[f"recon_{variable}"]
                if same(prod_value, recon_value):
                    continue
                history = audits.get((dt, variable), [])
                event = history[-1] if history else None
                if event:
                    expected = event["new_value"] if event["state"] == "applied" else event["old_value"] if event["state"] == "reverted" else None
                    audit_ok = expected is not None or (event["state"] == "applied" and event["new_value"] is None) or (event["state"] == "reverted" and event["old_value"] is None)
                    audit_ok = bool(audit_ok and same(expected, recon_value))
                    audit_recon["MATCH" if audit_ok else "MISMATCH"] += 1
                    if not audit_ok:
                        summary["latest_event_vs_current_reconstruction_disagreements"].append({"dateTime": dt, "variable": variable, "latest_event_id": event["id"], "state": event["state"], "event_expected_current": expected, "current_reconstruction": recon_value})
                else:
                    audit_ok = False
                    audit_recon["NO_EVENT"] += 1

                candidates = candidate_map.get((dt, variable), [])
                matching_candidates = [c for c in candidates if same(c["proposed_value"], recon_value)]
                candidate = matching_candidates[-1] if matching_candidates else (candidates[-1] if candidates else None)
                source_db = event.get("source_database") if event else candidate.get("source_database") if candidate else ""
                source_time = event.get("source_time") if event else candidate.get("source_time") if candidate else ""
                source_value = event.get("source_value") if event else candidate.get("source_value") if candidate else ""
                reason = event.get("reason") if event else candidate.get("reason") if candidate else ""
                batch_id = event.get("batch_key") if event else candidate.get("batch_id") if candidate else ""
                audit_source_match = bool(event and same(event.get("source_value"), recon_value) and int(event.get("source_time") or 0) == dt)
                if candidate and same(candidate.get("source_value"), recon_value) and int(candidate.get("source_time") or 0) == dt:
                    audit_source_match = True
                reason_text = " ".join(str(x or "") for x in (reason, candidate.get("rule", "") if candidate else "", candidate.get("reason", "") if candidate else ""))
                is_estimate = bool(re.search(r"estim(at|ate)|not measured|interpolat|vapor transfer|harmonic|regression|model-derived", reason_text, re.I))
                local_source = source_db in {"pocasi-loucka.eu_GW1000", "pocasi-loucka.eu_old", "old_weewx", "weewx_WH1080"}
                reference_source = any(term in str(source_db or "").lower() for term in ("luhamet", "chmi", "ilouka", "weather underground", "wunderground"))
                checked_source = source_checks.get((dt, variable))
                source_verified = bool(checked_source and checked_source.get("source_database") == source_db and same(checked_source.get("value"), recon_value) and same(source_value, recon_value))
                groups = []
                if protected:
                    groups.append("PROTECTED")
                if variable in ("rain", "rainRate"):
                    groups.append("G")
                if is_estimate:
                    groups.append("E")
                if source_verified and local_source and audit_ok and audit_source_match and not is_estimate:
                    groups.append("B")
                if not same(prod_value, None):
                    groups.append("F")
                elif not protected and variable not in ("rain", "rainRate") and not is_estimate:
                    if source_verified and local_source and audit_ok and audit_source_match:
                        groups.append("D")
                    else:
                        groups.append("F")
                if variable in ("rain", "rainRate"):
                    risk = "E4_AND_PROTECTED" if protected else "E4"
                    batch = "PROTECTED" if protected else "G"
                    provenance = "E4_SOURCE_CLAIM_REQUIRES_RAW_RAIN_SEMANTICS"
                    eligible = False
                elif protected:
                    risk = "PROTECTED"
                    batch = "PROTECTED"
                    provenance = "ESTIMATED" if is_estimate else "AUDIT_LINKED" if event else "UNRESOLVED"
                    eligible = False
                elif is_estimate:
                    risk = "E5_ESTIMATED"
                    batch = "E"
                    provenance = "ESTIMATED_OR_DERIVED_NOT_HISTORICALLY_MEASURED"
                    eligible = False
                elif not event:
                    risk = "E3_UNRESOLVED_PROVENANCE"
                    batch = "F"
                    provenance = "NO_MATCHING_AUDIT_EVENT"
                    eligible = False
                elif not audit_ok:
                    risk = "E3_AUDIT_STATE_CONFLICT"
                    batch = "F"
                    provenance = "LATEST_AUDIT_DOES_NOT_MATCH_CURRENT_RECONSTRUCTION"
                    eligible = False
                elif not same(prod_value, None):
                    risk = "E3_EXISTING_VALUE_CONFLICT"
                    batch = "F"
                    provenance = "AUDIT_LINKED_SOURCE_NOT_PRODUCTION_APPROVAL"
                    eligible = False
                elif audit_source_match and source_verified and local_source:
                    risk = "E2_NULL_FILL_SOURCE_CLAIM"
                    batch = "D"
                    provenance = "EXACT_LOCAL_SOURCE_VALUE_REQUERIED"
                    eligible = True
                else:
                    risk = "E3_SOURCE_UNVERIFIED"
                    batch = "F"
                    provenance = "REFERENCE_SOURCE_OR_AUDIT_LINK_UNVERIFIED"
                    eligible = False
                if protected:
                    operation_batch = f"MIG-PROTECTED-{protected}"
                else:
                    operation_batch = f"MIG-{batch}-{variable}-{datetime.fromtimestamp(dt, LOCAL).year}"
                expected_hash = sha({"dateTime": dt, "variable": variable, "value": canon_scalar(prod_value)})
                proposed_hash = sha({"dateTime": dt, "variable": variable, "value": canon_scalar(recon_value)})
                record = {
                    "dateTime": dt, "dateTime_utc": datetime.fromtimestamp(dt, timezone.utc).isoformat(),
                    "dateTime_europe_prague": local_iso, "variable": variable,
                    "production_value": json.dumps(prod_value, ensure_ascii=False, separators=(",", ":")),
                    "reconstruction_value": json.dumps(recon_value, ensure_ascii=False, separators=(",", ":")),
                    "operation_type": "INVALIDATE" if prod_value is not None and recon_value is None else "NULL_FILL" if prod_value is None and recon_value is not None else "UPDATE",
                    "source_database": source_db or "", "source_time": source_time or "",
                    "source_value": json.dumps(source_value, ensure_ascii=False, separators=(",", ":")) if source_value != "" else "",
                    "provenance_category": provenance,
                    "evidence_kind": "ESTIMATED_OR_DERIVED" if is_estimate else "VERIFIED_DIRECT_SOURCE_ROW" if source_verified else "REFERENCE_STATION_CONTEXT_NOT_LOCAL_MEASUREMENT" if reference_source else "RECONSTRUCTION_OR_DERIVED_SOURCE_NOT_PRIMARY" if source_db == "loucka_reconstruction" else "LOCAL_SOURCE_VALUE_CLAIM_NOT_REQUERIED" if audit_source_match else "UNVERIFIED_OR_CONFLICTING",
                    "audit_event_id": event.get("id", "") if event else "", "audit_batch_key": event.get("batch_key", "") if event else "",
                    "audit_state": event.get("state", "") if event else "", "audit_created_at": event.get("created_at", "") if event else "",
                    "audit_applied_at": event.get("applied_at", "") if event else "", "audit_old_value": event.get("old_value", "") if event else "",
                    "audit_new_value": event.get("new_value", "") if event else "", "audit_reason": reason or "",
                    "candidate_batch_id": candidate.get("batch_id", "") if candidate else "", "candidate_rule": candidate.get("rule", "") if candidate else "",
                    "candidate_reason": candidate.get("reason", "") if candidate else "", "risk_category": risk,
                    "approval_batch_id": operation_batch, "expected_old_state": "NULL" if prod_value is None else "VALUE",
                    "candidate_batch_state": batches.get(candidate.get("batch_id"), {}).get("state", "") if candidate else "",
                    "audit_batch_state": batches.get(event.get("batch_key"), {}).get("state", "") if event else "",
                    "classification_groups": ";".join(groups),
                    "source_value_verification_status": "VERIFIED_DIRECT_SOURCE_ROW" if source_verified else "NOT_REQUERIED",
                    "source_row_units": checked_source.get("usUnits", "") if source_verified else "",
                    "source_row_interval": checked_source.get("interval", "") if source_verified else "",
                    "source_row_hash": sha({key: checked_source[key] for key in ("dateTime", "usUnits", "interval", "variable", "value")}) if source_verified else "",
                    "source_value_verification_status": "VERIFIED_DIRECT_SOURCE_ROW" if source_verified else "NOT_REQUERIED",
                    "source_row_units": checked_source.get("usUnits", "") if source_verified else "",
                    "source_row_interval": checked_source.get("interval", "") if source_verified else "",
                    "source_row_hash": sha({key: checked_source[key] for key in ("dateTime", "usUnits", "interval", "variable", "value")}) if source_verified else "",
                    "expected_old_hash": expected_hash, "proposed_value_hash": proposed_hash,
                    "audit_state_matches_current_reconstruction": str(audit_ok).lower(), "protected_period": protected,
                    "technical_test_eligibility": "TEST_ELIGIBLE_IF_CLONE_AVAILABLE" if eligible else "BLOCKED",
                    "production_approval_status": "REQUIRES_SEPARATE_OWNER_APPROVAL",
                    "full_row_json": "", "full_row_hash": "",
                    "audit_event_refs": json.dumps([int(x["id"]) for x in history], separators=(",", ":")),
                }
                writer.writerow(record)
                counts[record["operation_type"]] += 1; field_counts[variable] += 1; batch_counts[batch] += 1; risk_counts[risk] += 1
                if not event:
                    summary["unmatched_audit_event_count"] += 1

        for full_row in load_pages("source_missing_rows.jsonl"):
            dt = int(full_row["dateTime"])
            protected = local_protected(dt)
            year = datetime.fromtimestamp(dt, LOCAL).year
            summary["missing_row_year_counts"][str(year)] += 1
            if protected:
                summary["missing_row_protected_counts"][protected] += 1
            row_events = audits_by_time.get(dt, [])
            refs = [int(e["id"]) for e in row_events]
            summary["missing_row_audit_coverage"]["WITH_AUDIT_EVENTS" if refs else "NO_AUDIT_EVENTS"] += 1
            row_json = json.dumps(full_row, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
            row_hash = sha(row_canonical(full_row))
            if protected:
                batch, risk, provenance, eligible = "PROTECTED", "PROTECTED", "ROW_SOURCE_NOT_INDEPENDENTLY_VERIFIED", False
            elif refs:
                batch, risk, provenance, eligible = "A", "E3_SOURCE_ROW_NOT_VERIFIED", "ROW_HAS_FIELD_AUDIT_EVENTS_ONLY", False
            else:
                batch, risk, provenance, eligible = "A", "E3_SOURCE_UNVERIFIED", "NO_ROW_LEVEL_SOURCE_OR_AUDIT_EVIDENCE", False
            row_sources = sorted({str(e.get("source_database") or "") for e in row_events if e.get("source_database")})
            row_source_times = [{"event_id": int(e["id"]), "source_time": e.get("source_time"), "source_database": e.get("source_database"), "variable": e.get("variable"), "source_value": e.get("source_value"), "reason": e.get("reason")} for e in row_events]
            insert_groups = (["A", "PROTECTED"] if protected else ["A"])
            writer.writerow({
                "dateTime": dt, "dateTime_utc": datetime.fromtimestamp(dt, timezone.utc).isoformat(),
                "dateTime_europe_prague": datetime.fromtimestamp(dt, LOCAL).isoformat(), "variable": "__ARCHIVE_ROW__",
                "production_value": "null", "reconstruction_value": "", "operation_type": "INSERT",
                "source_database": json.dumps(row_sources, ensure_ascii=False, separators=(",", ":")),
                "source_time": json.dumps([x["source_time"] for x in row_source_times], separators=(",", ":")),
                "source_value": json.dumps([x["source_value"] for x in row_source_times], separators=(",", ":")),
                "provenance_category": provenance, "evidence_kind": "FULL_ROW_FROM_RECONSTRUCTION_ONLY",
                "audit_event_id": "", "audit_batch_key": "", "audit_state": "", "audit_created_at": "", "audit_applied_at": "",
                "audit_old_value": "", "audit_new_value": "", "audit_reason": "",
                "candidate_batch_id": "", "candidate_rule": "", "candidate_reason": "", "risk_category": risk,
                "approval_batch_id": f"MIG-{batch}-ROW-{year}", "expected_old_state": "ROW_ABSENT",
                "candidate_batch_state": "", "audit_batch_state": "", "classification_groups": ";".join(insert_groups),
                "source_value_verification_status": "ROW_SOURCE_NOT_VERIFIED", "source_row_units": "", "source_row_interval": "", "source_row_hash": "",
                "expected_old_hash": sha({"dateTime": dt, "row_state": "ABSENT"}), "proposed_value_hash": row_hash,
                "audit_state_matches_current_reconstruction": "not_applicable", "protected_period": protected,
                "technical_test_eligibility": "BLOCKED_SOURCE_ROW_NOT_VERIFIED", "production_approval_status": "REQUIRES_SEPARATE_OWNER_APPROVAL",
                "full_row_json": row_json, "full_row_hash": row_hash, "audit_event_refs": json.dumps(refs, separators=(",", ":")),
                "audit_reason": json.dumps([x["reason"] for x in row_source_times], ensure_ascii=False, separators=(",", ":")),
            })
            counts["INSERT"] += 1; batch_counts[batch] += 1; risk_counts[risk] += 1

    for key in ("operation_counts", "field_counts", "batch_counts", "risk_counts", "audit_state_reconciliation", "missing_row_year_counts", "missing_row_protected_counts", "missing_row_audit_coverage"):
        summary[key] = dict(summary[key])
    summary["row_level_export"] = {
        "file": csv_path.name,
        "operation_count": sum(summary["operation_counts"].values()),
        "archive_insert_count": summary["operation_counts"].get("INSERT", 0),
        "field_update_count": sum(summary["field_counts"].values()),
        "row_hashes_cover_all_exported_reconstruction_insert_columns": True,
        "row_json_fields_per_insert": 80,
    }
    (ROOT / "MIGRATION_DIFF_STATUS.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    summary["classification_group_counts"] = dict(Counter(group for row in csv.DictReader(csv_path.open(encoding="utf-8")) for group in row["classification_groups"].split(";") if group))
    (ROOT / "MIGRATION_DIFF_STATUS.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"operations": summary["row_level_export"]["operation_count"], "field_counts": summary["field_counts"], "batch_counts": summary["batch_counts"], "classification_group_counts": summary["classification_group_counts"], "audit_reconciliation": summary["audit_state_reconciliation"], "diff_csv_bytes": csv_path.stat().st_size}, ensure_ascii=False))


if __name__ == "__main__":
    main()
