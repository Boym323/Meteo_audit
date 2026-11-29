#!/usr/bin/env python3
"""Read-only, seven-day-window reconciliation for v1/v2 shared archive evidence."""
from __future__ import annotations
import argparse, json, os, time, sys
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from meteo_audit.archive_sync_writer import SOURCE_SCHEMA, TARGET_SCHEMA, pymysql_connection_from_env
from meteo_audit.archive_sync_reconcile import reconcile_full
from meteo_audit.archive_sync import PROTECTED_LOWER_BOUND


def weekly_reconcile(source, target, start: int = PROTECTED_LOWER_BOUND + 1):
    """Reconcile the trailing week using the independently scoped connections."""
    source_cur = source.cursor()
    target_cur = target.cursor()
    try:
        source_cur.execute(f"SELECT MAX(dateTime) m FROM `{SOURCE_SCHEMA}`.`archive`")
        source_max = int(source_cur.fetchone()["m"] or start - 1)
        target_cur.execute(f"SELECT MAX(dateTime) m FROM `{TARGET_SCHEMA}`.`archive`")
        target_max = int(target_cur.fetchone()["m"] or start - 1)
    finally:
        source_cur.close()
        target_cur.close()
    end = max(source_max, target_max) + 1
    return reconcile_full(source, target, max(start, end - 7 * 86400), end, 7)

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--mode",choices=("weekly","full"),default="weekly");p.add_argument("--start",type=int,default=PROTECTED_LOWER_BOUND+1);p.add_argument("--end",type=int);p.add_argument("--window-days",type=int,choices=range(1,8),default=7);p.add_argument("--state-path");a=p.parse_args()
    state_path=Path(a.state_path or ("/var/lib/loucka-archive-sync/periodic-reconcile.json" if a.mode=="weekly" else "/var/lib/loucka-archive-sync/periodic-full-reconcile.json"))
    source=target=None;started=time.monotonic()
    try:
        source=pymysql_connection_from_env(SOURCE_SCHEMA,readonly=True);target=pymysql_connection_from_env(TARGET_SCHEMA,readonly=True)
        if a.mode=="weekly":
            report=weekly_reconcile(source,target,a.start)
        else:report=reconcile_full(source,target,a.start,a.end,a.window_days)
        report={**report,"mode":a.mode,"observed_utc":datetime.now(timezone.utc).isoformat(),"duration_seconds":round(time.monotonic()-started,3)}
        print(json.dumps(report,ensure_ascii=False,indent=2));return 0 if report["integrity_status"]=="PASS" else 2
    except Exception as exc:
        report={"mode":a.mode,"status":"ERROR","observed_utc":datetime.now(timezone.utc).isoformat(),"duration_seconds":round(time.monotonic()-started,3),"errors":[f"{type(exc).__name__}: {str(exc)[:500]}"]}
        print(json.dumps(report,ensure_ascii=False,indent=2));return 1
    finally:
        if source is not None:source.close()
        if target is not None:target.close()
        state_path.parent.mkdir(parents=True,exist_ok=True)
        temporary=state_path.with_suffix(state_path.suffix+".tmp")
        temporary.write_text(json.dumps(report,ensure_ascii=False,sort_keys=True)+"\n",encoding="utf-8")
        os.chmod(temporary,0o640);temporary.replace(state_path)
if __name__=="__main__":raise SystemExit(main())
