#!/usr/bin/env python3
"""Print a read-only archive-sync split-v2 health snapshot as JSON."""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from meteo_audit.archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, pymysql_connection_from_env
from meteo_audit.archive_sync_split import monitoring_snapshot


def main() -> int:
    source = pymysql_connection_from_env(SOURCE_SCHEMA, readonly=True)
    target = pymysql_connection_from_env(TARGET_SCHEMA, readonly=True)
    try:
        print(json.dumps(monitoring_snapshot(
            source, target,
            ("/var/lib/loucka-archive-sync/periodic-reconcile.json",
             "/var/lib/loucka-archive-sync/periodic-full-reconcile.json"),
            state_path="/var/lib/loucka-archive-sync/health.json"),
            ensure_ascii=False, indent=2, default=str))
    finally:
        source.close()
        target.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
