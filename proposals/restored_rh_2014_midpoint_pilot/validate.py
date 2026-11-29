#!/usr/bin/env python3
"""Validate the frozen source evidence, one-operation payload, manifest and simulation."""
import csv, hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
manifest = json.loads((ROOT / "manifest.json").read_text())
assert manifest["schema"] == "loucka-restored-rh-2014-midpoint-pilot-v1"
for item in manifest["files"]:
    b = (ROOT / item["path"]).read_bytes()
    assert len(b) == item["bytes"]
    assert hashlib.sha256(b).hexdigest() == item["sha256"], item["path"]
ops = json.loads((ROOT / "corrections.json").read_text())
assert len(ops) == 1
op = ops[0]
assert (op["operation"], op["timestamp"], op["variable"], op["new_value"], op["expected_old_value"]) == ("update", 1401550800, "outHumidity", 54, None)
assert op["us_units"] == 16 and op["interval_minutes"] == 5
assert "RESTORED" in op["reason"] and "MODERATE provenance" in op["reason"]
assert "not established as independent sensors" in op["reason"]
evidence = json.loads((ROOT / "source_evidence.json").read_text())
target = evidence["source_target"]
assert all(target["archive_rows_present"].values())
rh = target["outHumidity_percent"]
assert rh == {"loucka_reconstruction": None, "pocasi-loucka.eu": None, "pocasi-loucka.eu_GW1000": None,
             "pocasi-loucka.eu_old": 54, "old_weewx": 54, "weewx_WH1080": 54}
neighbors = evidence["neighbors"]
assert [x["outHumidity_percent_all_six"] for x in neighbors] == [52, 56]
assert (52 + 56) / 2 == op["new_value"]
assert all(x["outTemp_c_all_six"] == 16.2 for x in neighbors)
assert evidence["change_history"]["events_found"] == 0
assert evidence["reference_context"]["exact_timestamp_match"] is False
assert evidence["cohort_context"]["current_same_value_run_length_in_target_null_cohort"] == 1
assert evidence["decision"]["historical_removal_not_ruled_out"] is True
assert [x["timestamp"] for x in evidence["bounded_alternative_screen"]] == [1401534900, 1401535800, 1401545400, 1401551400]
assert all(x["disposition"] == "REVIEW_REQUIRED" for x in evidence["bounded_alternative_screen"])
with (ROOT / "corrections.csv").open(newline="", encoding="utf-8") as f:
    rows = list(csv.DictReader(f))
assert len(rows) == 1 and int(rows[0]["timestamp"]) == op["timestamp"]
batch = json.loads((ROOT / "weather_mcp_batches.json").read_text())
assert len(batch) == 1 and len(batch[0]["operations"]) == 1 and batch[0]["max_batch_size"] == 50
sim = json.loads((ROOT / "simulation.json").read_text())
assert sim["status"] == "PASS" and sim["physical_inserts"] == 0 and sim["updates_to_existing_rows"] == 1
assert sim["before"]["outHumidity"] is None and sim["after"]["outHumidity"] == 54
assert sim["unchanged_fields"] == ["dateTime", "interval", "outTemp", "rain", "rainRate", "usUnits", "windSpeed"]
print(json.dumps({"status": "PASS", "operations": 1, "source_target_rows_all_six": True,
                  "all_six_neighbors_midpoint": True, "change_events": 0,
                  "simulation": "PASS", "database_access": "NONE", "staging": False,
                  "actual_mcp_dry_run": "NOT_RUN", "application": "NOT_APPLIED"}))
