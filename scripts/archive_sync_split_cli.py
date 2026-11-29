#!/usr/bin/env python3
"""Run or preview one bounded split-v2 archive synchronization lane."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from meteo_audit.archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, pymysql_connection_from_env
from meteo_audit.archive_sync_split import DEFAULT_HISTORY_WINDOW_DAYS, preview_cycle, run_cycle


def _record_failure(path: str | None, exc: BaseException) -> None:
    if not path:
        return
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    current = {"count": 0}
    try:
        current = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        pass
    current = {"count": int(current.get("count", 0)) + 1,
               "last_reason": f"{type(exc).__name__}: {str(exc)[:500]}",
               "last_failure_utc": datetime.now(timezone.utc).isoformat()}
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(json.dumps(current, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o640)
    temporary.replace(target)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("preview", "run-once"):
        sub = commands.add_parser(command)
        sub.add_argument("--batch-size", type=int, default=100, choices=range(1, 101))
        sub.add_argument("--lane", choices=("FAST", "HISTORY"), default="FAST")
        sub.add_argument("--window-days", type=int, default=DEFAULT_HISTORY_WINDOW_DAYS, choices=range(1, 8))
        sub.add_argument("--state-path", default=os.environ.get("LOUCKA_SYNC_STATE_DIR", "/var/lib/loucka-archive-sync") + "/health.json")
    args = parser.parse_args()
    source = target = None
    try:
        source = pymysql_connection_from_env(SOURCE_SCHEMA, readonly=True)
        target = pymysql_connection_from_env(TARGET_SCHEMA, readonly=args.command == "preview")
        if args.command == "preview":
            result = preview_cycle(source, target, batch_size=args.batch_size, lane=args.lane, window_days=args.window_days)
        else:
            result = run_cycle(source, target, batch_size=args.batch_size, lane=args.lane, window_days=args.window_days)
        print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
        return 0
    except Exception as exc:
        _record_failure(args.state_path, exc)
        print(f"archive sync failed: {type(exc).__name__}: {str(exc)[:500]}", file=sys.stderr)
        return 1
    finally:
        if source is not None:
            source.close()
        if target is not None:
            target.close()


if __name__ == "__main__":
    raise SystemExit(main())
