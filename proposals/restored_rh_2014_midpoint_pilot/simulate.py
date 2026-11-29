#!/usr/bin/env python3
"""Deterministically simulate the single RH update without database access."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
op = json.loads((ROOT / "corrections.json").read_text())[0]
target = {
    "dateTime": 1401550800,
    "usUnits": 16,
    "interval": 5,
    "outTemp": 16.2,
    "outHumidity": None,
    "rain": 0,
    "rainRate": 0,
    "windSpeed": 24.48,
}
assert target["dateTime"] == op["timestamp"]
assert target[op["variable"]] == op["expected_old_value"]
before = dict(target)
target[op["variable"]] = op["new_value"]
unchanged = sorted(k for k in before if k != op["variable"] and before[k] == target[k])
assert len(unchanged) == len(before) - 1
result = {
    "status": "PASS",
    "simulation": "offline_only_not_weather_mcp_dry_run",
    "field_operations": 1,
    "unique_timestamps": 1,
    "physical_inserts": 0,
    "updates_to_existing_rows": 1,
    "before": before,
    "after": target,
    "unchanged_fields": unchanged,
    "database_access": "NONE",
    "database_writes": 0,
    "staging": False,
    "application": "NOT_APPLIED",
}
(ROOT / "simulation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({k: v for k, v in result.items() if k not in ("before", "after", "unchanged_fields")}))
