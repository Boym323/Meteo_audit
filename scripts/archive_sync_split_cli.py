#!/usr/bin/env python3
"""Run one explicitly requested split-v2 archive sync cycle."""
from __future__ import annotations

import argparse
import json

from meteo_audit.archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, pymysql_connection_from_env
from meteo_audit.archive_sync_split import preview_cycle, run_cycle


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("preview", "run-once"):
        sub = commands.add_parser(command)
        sub.add_argument("--batch-size", type=int, default=100, choices=range(1, 101))
    args = parser.parse_args()
    source = pymysql_connection_from_env(SOURCE_SCHEMA, readonly=True)
    target = pymysql_connection_from_env(TARGET_SCHEMA, readonly=args.command == "preview")
    try:
        result = preview_cycle(source, target, batch_size=args.batch_size) if args.command == "preview" else run_cycle(source, target, batch_size=args.batch_size)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    finally:
        source.close()
        target.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
