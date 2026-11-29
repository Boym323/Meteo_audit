#!/usr/bin/env python3
"""Read-only mixed v1/v2 reconciliation; exits 2 when review is required."""
from __future__ import annotations

import argparse
import json
import time

from meteo_audit.archive_sync import PROTECTED_LOWER_BOUND
from meteo_audit.archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, pymysql_connection_from_env
from meteo_audit.archive_sync_reconcile import reconcile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("weekly", "full"))
    parser.add_argument("--end-utc", type=int, help="exclusive Unix timestamp; default current time")
    args = parser.parse_args()
    end = args.end_utc if args.end_utc is not None else int(time.time()) + 1
    start = PROTECTED_LOWER_BOUND + 1
    if args.mode == "weekly":
        start = max(start, end - 7 * 86400)
    source = pymysql_connection_from_env(SOURCE_SCHEMA, readonly=True)
    try:
        target = pymysql_connection_from_env(TARGET_SCHEMA, readonly=True)
        try:
            result = reconcile(source, target, start=start, end=end)
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["status"] == "PASS" else 2
        finally:
            target.close()
    finally:
        source.close()


if __name__ == "__main__":
    raise SystemExit(main())
