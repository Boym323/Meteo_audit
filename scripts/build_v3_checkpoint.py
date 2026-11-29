#!/usr/bin/env python3
"""HISTORICAL BUILDER: v3 is immutable; use scripts/build_v4_checkpoint.py."""
raise SystemExit("v3 checkpoint is immutable; use scripts/build_v4_checkpoint.py")
from pathlib import Path
import hashlib, json, zipfile

ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = ROOT / "loucka_historical_audit_and_priority_corrections_v3.zip"
EXCLUDE_PARTS = {".git", ".venv", "__pycache__", "runs"}
EXCLUDE_NAMES = {".env", ZIP_PATH.name, "loucka_historical_audit_and_priority_corrections_v1.zip",
                 "loucka_historical_audit_and_priority_corrections_v2.zip", "estimated_short_temperature_gaps_v2.1.zip",
                 "2026-11-13-v3-checkpoint-manifest.json", "2026-11-13-v3-clean-extract-validation.json"}

files = []
for p in ROOT.rglob("*"):
    if not p.is_file() or p == ZIP_PATH:
        continue
    rel = p.relative_to(ROOT)
    if any(part in EXCLUDE_PARTS for part in rel.parts) or p.name in EXCLUDE_NAMES:
        continue
    if p.suffix in {".pyc", ".pyo"} or p.name.startswith(".") and p.name not in {".env.example", ".gitignore"}:
        continue
    files.append(p)
files.sort(key=lambda x: x.relative_to(ROOT).as_posix())

contents = [{"path": p.relative_to(ROOT).as_posix(), "bytes": p.stat().st_size,
             "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
manifest = {
    "schema": "loucka-audit-v3-checkpoint-manifest-v1",
    "archive": ZIP_PATH.name,
    "snapshot_created_utc": "2026-11-13T21:10:00Z",
    "status": "INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION",
    "manifest_self_hash_note": "MANIFEST.json is the sole excluded member from its own file list; detached manifest records the ZIP hash.",
    "database_access": "NONE_DURING_PACKAGING",
    "database_writes": 0,
    "staging": False,
    "publication": False,
    "protected_q1_2018": True,
    "protected_2021_diagnostics_only": True,
    "main_report_count": 18,
    "active_correction_operation_count": 65,
    "active_estimated_operations": 21,
    "active_restored_operations": 44,
    "active_unique_timestamps": 56,
    "active_physical_rows_if_applied": 54,
    "updates_to_preexisting_rows_if_applied": 8,
    "same_batch_field_fills_if_applied": 3,
    "user_approved_operations": 0,
    "actual_weather_mcp_dry_run": False,
    "applied_operations": 0,
    "limitations": ["No proposal is approved, staged, or applied.", "Local simulations are not a Weather MCP dry-run.", "Historical lineage and meteorological correctness remain subject to documented limitations."],
    "file_count_excluding_manifest": len(contents),
    "contents": contents,
}
with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for p in files:
        z.write(p, p.relative_to(ROOT).as_posix())
    z.writestr("MANIFEST.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

detached = dict(manifest)
detached["archive_sha256"] = hashlib.sha256(ZIP_PATH.read_bytes()).hexdigest()
detached["archive_bytes"] = ZIP_PATH.stat().st_size
detached["file_count_including_internal_manifest"] = len(files) + 1
out = ROOT / "reports" / "2026-11-13-v3-checkpoint-manifest.json"
out.write_text(json.dumps(detached, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"archive": str(ZIP_PATH), "archive_bytes": ZIP_PATH.stat().st_size,
                  "archive_sha256": detached["archive_sha256"], "files": len(files) + 1}))
