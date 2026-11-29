#!/usr/bin/env python3
"""Create page-level resumability and integrity evidence for the MCP exports."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WATERMARK = 1794907800


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main():
    streams = {
        "shared_row_field_diffs": ("source_diff_rows.jsonl", "dateTime keyset; 1000 timestamps/page; partitioned by UTC year"),
        "reconstruction_only_full_rows": ("source_missing_rows.jsonl", "dateTime keyset; 200 rows/page; partitioned by UTC year"),
        "reconstruction_changes": ("audit_by_id.jsonl", "primary id keyset; 1000 events/page; id <= 135447"),
        "reconstruction_candidates": ("reconstruction_candidates.jsonl", "(batch_id, ordinal) keyset; 100 rows/page"),
    }
    out = {"schema": "loucka-keyset-export-checkpoints-v1", "dateTime_inclusive_watermark": WATERMARK, "audit_id_inclusive_watermark": 135447, "streams": {}}
    for name, (filename, method) in streams.items():
        path = ROOT / filename
        pages = []
        for number, line in enumerate(path.open(encoding="utf-8"), 1):
            data = json.loads(line)
            rows = data["rows"] if isinstance(data, dict) else data
            if not rows:
                raise SystemExit(f"empty export page in {filename}:{number}")
            first, last = rows[0], rows[-1]
            page = {"page": number, "row_count": len(rows), "sha256": sha(line.rstrip("\n").encode("utf-8"))}
            if name == "shared_row_field_diffs":
                page.update({"utc_year": data["period_utc_year"], "first_dateTime": first["dateTime"], "last_dateTime": last["dateTime"], "resume_after_dateTime": last["dateTime"]})
            elif name == "reconstruction_only_full_rows":
                page.update({"utc_year": data["period_utc_year"], "first_dateTime": first["dateTime"], "last_dateTime": last["dateTime"], "resume_after_dateTime": last["dateTime"]})
            elif name == "reconstruction_changes":
                page.update({"first_id": first["id"], "last_id": last["id"], "resume_after_id": last["id"]})
            else:
                page.update({"first_batch_id": first["batch_id"], "first_ordinal": first["ordinal"], "last_batch_id": last["batch_id"], "last_ordinal": last["ordinal"], "resume_after": [last["batch_id"], last["ordinal"]]})
            pages.append(page)
        out["streams"][name] = {"file": filename, "method": method, "page_count": len(pages), "row_count": sum(p["row_count"] for p in pages), "file_sha256": sha(path.read_bytes()), "pages": pages}
    (ROOT / "MIGRATION_EXPORT_CHECKPOINTS.json").write_text(json.dumps(out, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({name: {k: v for k, v in stream.items() if k != "pages"} for name, stream in out["streams"].items()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
