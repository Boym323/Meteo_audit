#!/usr/bin/env python3
"""Guarded MariaDB runner for the three source-requeried NULL_FILL tests.

Default operation is dry-run. Apply is intentionally gated on an approved,
hash-pinned manifest and a separate disposable MariaDB instance.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
MANIFEST = HERE / "MIGRATION_TEST_MANIFEST.json"
EXPECTED_DIFF_SHA = "8adda4e543ea7a0128d919689efe2f18475e1330488cd9e4dfb98b21c5eb5780"
EXPECTED_COLUMN_SIG = "4439bc5c7ed892d126ecb586c3d64b87e5894f50d01df843a5d3b171313fc135"
EXPECTED_KEYS = {(1373320800, "outTemp"), (1401297300, "outHumidity"), (1401550800, "outHumidity")}
IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_manifest(path):
    data = json.loads(Path(path).read_text())
    ops = data.get("operations", [])
    keys = {(int(x["dateTime"]), x["variable"]) for x in ops}
    if data.get("schema") != "loucka-isolated-test-operations-v1" or len(ops) != 3 or keys != EXPECTED_KEYS:
        raise ValueError("Manifest schema or exact three-operation allowlist mismatch")
    if data.get("source_diff_sha256") != EXPECTED_DIFF_SHA or data.get("source_column_signature_sha256") != EXPECTED_COLUMN_SIG:
        raise ValueError("Manifest source digest/signature mismatch")
    for x in ops:
        if x.get("old", "not-null") is not None or x.get("expected_old_state") != "NULL":
            raise ValueError("Only the three NULL_FILL operations are allowed")
        if x.get("provenance", "").startswith("EXACT_LOCAL_SOURCE_VALUE_REQUERIED") is False:
            raise ValueError("Unverified source provenance")
        if str(x.get("new")) != str(x.get("source_value")):
            raise ValueError("Proposed/source value mismatch")
        if proposed_hash(x["new"], int(x["dateTime"]), x["variable"]) != x.get("proposed_value_hash"):
            raise ValueError("Proposed value hash mismatch")
    return data, sha256(path)


def sql_quote(s):
    return "'" + str(s).replace("\\", "\\\\").replace("'", "\\'") + "'"


def cli_sql(args, sql):
    cmd = [args.client, "--defaults-extra-file=" + args.defaults_file, "--batch", "--raw", "--skip-column-names"]
    if args.host:
        cmd += ["--host", args.host]
    if args.port:
        cmd += ["--port", str(args.port)]
    cmd += ["--database", args.database, "--execute", sql]
    p = subprocess.run(cmd, text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode:
        raise RuntimeError("MariaDB client error: " + p.stderr.strip())
    return p.stdout.strip()


def digest_value(v):
    payload = {"type": "null"} if v is None else {"type": "number", "value": canonical_numeric(v)}
    b = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(b).hexdigest()


def canonical_numeric(value):
    from decimal import Decimal
    s = format(Decimal(str(value)).normalize(), "f")
    return s.rstrip("0").rstrip(".") if "." in s else s


def proposed_hash(value, date_time, variable):
    payload = {"dateTime": date_time, "variable": variable, "value": {"type": "number", "value": canonical_numeric(value)}}
    b = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(b).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--defaults-file", required=True, help="MariaDB client option file, mode 0600; never put passwords on command line")
    ap.add_argument("--host", required=True)
    ap.add_argument("--port", type=int, default=3306)
    ap.add_argument("--database", required=True)
    ap.add_argument("--expected-hostname", required=True)
    ap.add_argument("--expected-server-id", required=True, type=int)
    ap.add_argument("--expected-restore-receipt-sha256", required=True)
    ap.add_argument("--restore-receipt", required=True)
    ap.add_argument("--client", default="mariadb")
    ap.add_argument("--approved-manifest-sha256", help="Hash independently reviewed and approved by data owner")
    ap.add_argument("--apply", action="store_true", help="Apply then ROLLBACK; never commits")
    args = ap.parse_args()

    try:
        if not IDENT.fullmatch(args.database) or args.database in {"pocasi-loucka.eu", "loucka_reconstruction"}:
            raise ValueError("Forbidden or invalid target database")
        if not os.path.isfile(args.defaults_file) or (os.stat(args.defaults_file).st_mode & 0o077):
            raise ValueError("Client defaults file must exist and have permissions 0600 or stricter")
        data, manifest_hash = load_manifest(args.manifest)
        if data["target_policy"].get("expected_database") != args.database:
            raise ValueError("Manifest target database mismatch")
        receipt_hash = sha256(args.restore_receipt)
        if receipt_hash != args.expected_restore_receipt_sha256 or data["target_policy"].get("expected_restore_receipt_sha256") != receipt_hash:
            raise ValueError("Restore receipt hash is not pinned in manifest and CLI")
        receipt = json.loads(Path(args.restore_receipt).read_text())
        if receipt.get("target_database") != args.database or receipt.get("server_id") != args.expected_server_id:
            raise ValueError("Restore receipt target mismatch")
        if data["manifest_approval"].get("status") != "APPROVED" or not data["manifest_approval"].get("approved_by"):
            raise ValueError("Manifest approval is pending")
        if args.apply and args.approved_manifest_sha256 != manifest_hash:
            raise ValueError("--apply requires exact independently approved manifest SHA-256")

        ident = "`archive`"
        probe = cli_sql(args, "SELECT @@hostname,@@port,@@server_id,@@read_only,DATABASE()")
        cols = probe.split("\t")
        if len(cols) != 5 or cols[0] != args.expected_hostname or int(cols[2]) != args.expected_server_id or cols[4] != args.database or cols[3] not in {"0", "OFF"}:
            raise ValueError("Live target identity mismatch or target is read-only")
        if receipt.get("target_hostname") != cols[0] or receipt.get("schema_signature_sha256") != EXPECTED_COLUMN_SIG or receipt.get("separate_instance") is not True:
            raise ValueError("Restore receipt does not prove matching isolated target/schema")
        columns_out = cli_sql(args, "SHOW COLUMNS FROM " + ident)
        columns = [line.split("\t", 1)[0] for line in columns_out.splitlines() if line]
        if len(columns) != 80 or len(set(columns)) != 80 or "dateTime" not in columns:
            raise ValueError("Target archive is not the expected 80-column table")

        def fetch(op):
            field = op["variable"]
            if not IDENT.fullmatch(field) or field not in columns:
                raise ValueError("Unsafe or missing archive column")
            out = cli_sql(args, f"SELECT `{field}` FROM {ident} WHERE `dateTime`={int(op['dateTime'])}")
            if out == "":
                raise ValueError("Target row missing")
            return None if out == "NULL" else out

        for op in data["operations"]:
            current = fetch(op)
            if current is not None or digest_value(current) != op["expected_old_hash"]:
                raise ValueError(f"Expected original NULL/hash mismatch at {op['dateTime']} {op['variable']}")

        if not args.apply:
            print(json.dumps({"mode": "DRY-RUN", "manifest_sha256": manifest_hash, "target": probe, "column_count": len(columns), "operations_checked": len(data["operations"]), "values": "all expected NULL", "writes": 0}, indent=2))
            return 0

        # Use one SQL connection/session. Every mutation is rolled back even
        # after validation failure. There is intentionally no COMMIT path.
        updates = []
        for op in data["operations"]:
            updates.append(f"UPDATE {ident} SET `{op['variable']}`={sql_quote(op['new'])} WHERE `dateTime`={int(op['dateTime'])} AND `{op['variable']}` IS NULL")
        body = ["SET SESSION TRANSACTION ISOLATION LEVEL SERIALIZABLE", "START TRANSACTION"]
        for stmt in updates:
            body.extend([stmt, "SELECT ROW_COUNT()"])
        for op in data["operations"]:
            body.append(f"SELECT `{op['variable']}` FROM {ident} WHERE `dateTime`={int(op['dateTime'])}")
        body.append("ROLLBACK")
        out = cli_sql(args, "; ".join(body))
        lines = out.splitlines()
        counts, vals = lines[:3], lines[3:]
        expected_vals = [canonical_numeric(x["new"]) for x in data["operations"]]
        if counts != ["1"] * 3 or [canonical_numeric(v) for v in vals] != expected_vals:
            raise RuntimeError("Row count or in-transaction integrity mismatch; connection ended and open transaction rolled back")
        print(json.dumps({"mode": "APPLY-VERIFY-ROLLBACK", "operations": 3, "integrity": "80-column table / three target values checked", "rollback": "issued", "commit": False}, indent=2))
        return 0
    except Exception as e:
        print("BLOCKED: " + str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
