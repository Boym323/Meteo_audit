#!/usr/bin/env python3
"""Read-only, fail-closed preflight for an approved test batch.

This program never applies a migration. It probes the source and target with
their actual MariaDB credentials, verifies target-only grants, checks a signed
backup/restore receipt, and checks every operation's expected target state.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import stat
import subprocess
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zoneinfo import ZoneInfo

PRODUCTION = "pocasi-loucka.eu"
RECONSTRUCTION = "loucka_reconstruction"
LOCAL = ZoneInfo("Europe/Prague")
EXPECTED_ARCHIVE_COLUMNS = 80
VALUE_FIELDS = {"outTemp", "outHumidity", "rain", "rainRate"}
WRITE_PRIVILEGES = {"INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP", "TRIGGER", "EVENT", "GRANT OPTION", "CREATE ROUTINE", "ALTER ROUTINE", "EXECUTE", "CREATE VIEW", "CREATE TEMPORARY TABLES", "LOCK TABLES", "REFERENCES", "INDEX"}


def scalar(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "boolean", "value": value}
    if isinstance(value, (int, float, Decimal)):
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError("nonfinite number")
        return {"type": "number", "value": "0" if number == 0 else format(number.normalize(), "f")}
    return {"type": "string", "value": str(value)}


def canonical(value) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha(value) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def same(a, b) -> bool:
    try:
        return scalar(a) == scalar(b)
    except (ValueError, InvalidOperation):
        return False


def protected_period(timestamp: int) -> str:
    local = datetime.fromtimestamp(int(timestamp), LOCAL)
    if local.year == 2018 and local.month <= 3:
        return "Q1_2018_EUROPE_PRAGUE"
    if local.year == 2021:
        return "YEAR_2021_EUROPE_PRAGUE"
    return ""


def validate_operation_rows(rows: list[dict], selected_batches: set[str], archive_columns: set[str]) -> list[str]:
    errors: list[str] = []
    seen: set[tuple[int, str]] = set()
    for index, row in enumerate(rows):
        try:
            dt = int(row["dateTime"])
        except Exception:
            errors.append(f"row {index}: invalid dateTime")
            continue
        variable = row.get("variable", "")
        key = (dt, variable)
        if key in seen:
            errors.append(f"row {index}: duplicate timestamp/variable {key}")
        seen.add(key)
        if row.get("approval_batch_id") not in selected_batches:
            errors.append(f"row {index}: batch is not explicitly selected")
        actual_protected = protected_period(dt)
        if actual_protected:
            errors.append(f"row {index}: protected timestamp {actual_protected}")
        if row.get("protected_period"):
            errors.append(f"row {index}: manifest protected_period is nonempty")
        groups = set(filter(None, row.get("classification_groups", "").split(";")))
        if groups & {"G", "E", "F", "PROTECTED", "A", "C"}:
            errors.append(f"row {index}: blocked classification group {sorted(groups)}")
        if row.get("risk_category") == "E4" or variable in {"rain", "rainRate"}:
            errors.append(f"row {index}: E4 rainfall is prohibited")
        if row.get("technical_test_eligibility") != "TEST_ELIGIBLE_IF_CLONE_AVAILABLE":
            errors.append(f"row {index}: not explicitly test-eligible")
        if row.get("operation_type") not in {"UPDATE", "NULL_FILL", "INVALIDATE", "INSERT"}:
            errors.append(f"row {index}: invalid operation type")
        if row.get("production_approval_status") != "REQUIRES_SEPARATE_OWNER_APPROVAL":
            errors.append(f"row {index}: production approval marker is unexpected")

        if row.get("operation_type") == "INSERT":
            try:
                full = json.loads(row["full_row_json"])
            except Exception:
                errors.append(f"row {index}: INSERT has no valid full_row_json")
                continue
            if len(full) != EXPECTED_ARCHIVE_COLUMNS or set(full) != archive_columns:
                errors.append(f"row {index}: INSERT must contain the exact {EXPECTED_ARCHIVE_COLUMNS}-column archive schema")
            if int(full.get("dateTime", -1)) != dt or full.get("usUnits") is None or full.get("interval") is None:
                errors.append(f"row {index}: INSERT must preserve dateTime, usUnits, and interval")
            full_canonical = {k: scalar(full[k]) for k in sorted(full)}
            if sha(full_canonical) != row.get("full_row_hash") or row.get("full_row_hash") != row.get("proposed_value_hash"):
                errors.append(f"row {index}: INSERT full-row hash mismatch")
            if row.get("expected_old_state") != "ROW_ABSENT":
                errors.append(f"row {index}: INSERT expected state must be ROW_ABSENT")
            if sha({"dateTime": dt, "row_state": "ABSENT"}) != row.get("expected_old_hash"):
                errors.append(f"row {index}: INSERT absent-row hash mismatch")
        else:
            if variable not in VALUE_FIELDS:
                errors.append(f"row {index}: field is not in the reviewed migration scope")
                continue
            try:
                old = json.loads(row["production_value"])
                new = json.loads(row["reconstruction_value"])
                expected_type = "INVALIDATE" if old is not None and new is None else "NULL_FILL" if old is None and new is not None else "UPDATE"
                if row["operation_type"] != expected_type:
                    errors.append(f"row {index}: operation type does not match old/new values")
                old_hash = sha({"dateTime": dt, "variable": variable, "value": scalar(old)})
                new_hash = sha({"dateTime": dt, "variable": variable, "value": scalar(new)})
                if old_hash != row.get("expected_old_hash") or new_hash != row.get("proposed_value_hash"):
                    errors.append(f"row {index}: field value hash mismatch")
                if row.get("expected_old_state") != ("NULL" if old is None else "VALUE"):
                    errors.append(f"row {index}: expected old state disagrees with production_value")
            except Exception as exc:
                errors.append(f"row {index}: invalid field values: {exc}")
            if row.get("source_value_verification_status") != "VERIFIED_DIRECT_SOURCE_ROW":
                errors.append(f"row {index}: source value has not been re-read from its source archive")
            if not row.get("source_row_hash") or not row.get("audit_event_id") or row.get("audit_state_matches_current_reconstruction") != "true":
                errors.append(f"row {index}: audit/source evidence is incomplete")
            try:
                source_value = json.loads(row["source_value"])
                if int(row["source_time"]) != dt or not same(source_value, new):
                    errors.append(f"row {index}: source timestamp/value does not match the proposed value")
                source_hash = sha({"dateTime": dt, "usUnits": int(row["source_row_units"]), "interval": int(row["source_row_interval"]), "variable": variable, "value": new})
                if source_hash != row["source_row_hash"]:
                    errors.append(f"row {index}: source-row hash mismatch")
            except Exception as exc:
                errors.append(f"row {index}: source-row proof is malformed: {exc}")
    return errors


def parse_grants(lines: list[str], target_schema: str, source: bool) -> list[str]:
    errors = []
    allowed_scopes = {"*.*", f"`{target_schema}`.*", f"{target_schema}.*"}
    for line in lines:
        text = line.strip().upper()
        if "GRANT USAGE ON *.*" in text:
            continue
        match = re.search(r"\bGRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s", line, re.I)
        if not match:
            errors.append("unrecognized grant or role membership")
            continue
        privileges = {x.strip().upper() for x in match.group(1).split(",")}
        scope = match.group(2).strip()
        if source:
            if privileges & WRITE_PRIVILEGES:
                errors.append("source account has write-capable privileges")
            if not privileges <= {"SELECT", "SHOW VIEW", "USAGE"}:
                errors.append("source account has unexpected privileges")
        else:
            if scope not in allowed_scopes - {"*.*"}:
                errors.append(f"target grant exceeds the test schema: {scope}")
            if "ALL PRIVILEGES" in privileges or "GRANT OPTION" in privileges:
                errors.append("target account has ALL PRIVILEGES or GRANT OPTION")
    return errors


def scoped_privileges(lines: list[str], target_schema: str) -> set[str]:
    result: set[str] = set()
    allowed = {f"`{target_schema}`.*", f"{target_schema}.*"}
    for line in lines:
        match = re.search(r"\bGRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s", line, re.I)
        if not match or match.group(2).strip() not in allowed:
            continue
        privileges = {x.strip().upper() for x in match.group(1).split(",")}
        if "ALL PRIVILEGES" in privileges:
            result.update({"SELECT", "INSERT", "UPDATE", "DELETE"})
        else:
            result.update(privileges)
    return result


def safe_cnf(path: Path) -> list[str]:
    errors = []
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
        if mode != 0o600:
            errors.append(f"credentials file must have mode 0600 (found {mode:o})")
        if path.resolve().is_relative_to(Path("/opt/meteo-audit").resolve()):
            errors.append("credentials file must be outside the audit workspace")
    except OSError:
        errors.append("credentials file is missing or unreadable")
    return errors


def mariadb_query(client: str, cnf: Path, host: str, port: int, database: str, sql: str) -> str:
    cmd = [client, f"--defaults-extra-file={cnf}", "--host", host, "--port", str(port), "--database", database,
           "--batch", "--raw", "--skip-column-names", "--default-character-set=utf8mb4", "--execute", sql]
    result = subprocess.run(cmd, check=True, text=True, capture_output=True, timeout=30)
    return result.stdout.strip()


def probe(client: str, cnf: Path, host: str, port: int, database: str) -> dict:
    query = "SELECT @@hostname,@@port,@@server_id,@@version,@@read_only,DATABASE(),CURRENT_USER(),USER()"
    output = mariadb_query(client, cnf, host, port, database, query)
    parts = output.split("\t")
    if len(parts) != 8:
        raise ValueError("MariaDB identity probe returned an unexpected shape")
    return {"hostname": parts[0], "port": int(parts[1]), "server_id": int(parts[2]), "version": parts[3],
            "read_only": int(parts[4]), "database": parts[5], "account": parts[6], "login": parts[7]}


def verify_signed_restore(receipt_path: Path, signature_path: Path, public_key_path: Path, backup_path: Path,
                          restore_log_path: Path, target_identity: dict, client: str, target_cnf: Path,
                          target_host: str, target_port: int, target_db: str) -> list[str]:
    errors = []
    try:
        receipt_bytes = receipt_path.read_bytes()
        receipt = json.loads(receipt_bytes)
        sig = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(public_key_path), "-signature", str(signature_path), str(receipt_path)], capture_output=True, text=True, timeout=15)
        if sig.returncode != 0:
            errors.append("restore receipt signature did not verify with the DBA public key")
        backup_hash = file_sha256(backup_path)
        restore_log_hash = file_sha256(restore_log_path)
        if backup_hash != receipt.get("backup_sha256"):
            errors.append("backup file SHA-256 does not match signed restore receipt")
        if restore_log_hash != receipt.get("restore_log_sha256"):
            errors.append("restore log SHA-256 does not match signed restore receipt")
        if receipt.get("restore_exit_code") != 0:
            errors.append("restore receipt does not record exit code zero")
        if receipt.get("target_identity") != target_identity:
            errors.append("signed restore receipt target identity differs from the live target connection")
        if receipt.get("archive_column_count") != EXPECTED_ARCHIVE_COLUMNS:
            errors.append("restore receipt does not confirm all 80 archive columns")

        actual_count = int(mariadb_query(client, target_cnf, target_host, target_port, target_db, "SELECT COUNT(*) FROM archive"))
        if actual_count != int(receipt.get("archive_row_count", -1)):
            errors.append("restored archive row count differs from live target")
        schema_sql = "SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='archive'"
        if int(mariadb_query(client, target_cnf, target_host, target_port, target_db, schema_sql)) != EXPECTED_ARCHIVE_COLUMNS:
            errors.append("live target archive does not have 80 columns")
        schema_hash_sql = "SELECT SHA2(GROUP_CONCAT(CONCAT(ORDINAL_POSITION,':',COLUMN_NAME,':',COLUMN_TYPE,':',IS_NULLABLE) ORDER BY ORDINAL_POSITION SEPARATOR '|'),256) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='archive'"
        actual_schema_hash = mariadb_query(client, target_cnf, target_host, target_port, target_db, schema_hash_sql)
        if actual_schema_hash != receipt.get("archive_schema_sha256"):
            errors.append("live target archive schema hash differs from signed restore receipt")
        day_sql = "SELECT COALESCE(GROUP_CONCAT(TABLE_NAME ORDER BY TABLE_NAME SEPARATOR ','),'') FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME LIKE 'archive_day_%'"
        live_days = mariadb_query(client, target_cnf, target_host, target_port, target_db, day_sql).split(",")
        if sorted(live_days) != sorted(receipt.get("archive_day_tables", [])):
            errors.append("live archive_day_* inventory differs from signed restore receipt")
    except Exception as exc:
        errors.append(f"restore proof could not be validated: {type(exc).__name__}: {exc}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diff-csv", required=True, type=Path)
    parser.add_argument("--batch-id", action="append", required=True, help="Explicit test batch ID; may be repeated")
    parser.add_argument("--client", default="mariadb")
    parser.add_argument("--source-cnf", required=True, type=Path)
    parser.add_argument("--source-host", required=True)
    parser.add_argument("--source-port", type=int, default=3306)
    parser.add_argument("--source-db", default=PRODUCTION)
    parser.add_argument("--target-cnf", required=True, type=Path)
    parser.add_argument("--target-host", required=True)
    parser.add_argument("--target-port", type=int, default=3306)
    parser.add_argument("--target-db", required=True)
    parser.add_argument("--restore-receipt", required=True, type=Path)
    parser.add_argument("--restore-signature", required=True, type=Path)
    parser.add_argument("--dba-public-key", required=True, type=Path)
    parser.add_argument("--backup-file", required=True, type=Path)
    parser.add_argument("--restore-log", required=True, type=Path)
    args = parser.parse_args()

    errors = safe_cnf(args.source_cnf) + safe_cnf(args.target_cnf)
    if args.target_db in {PRODUCTION, RECONSTRUCTION}:
        errors.append("target schema is a live source schema")
    try:
        source_id = probe(args.client, args.source_cnf, args.source_host, args.source_port, args.source_db)
        target_id = probe(args.client, args.target_cnf, args.target_host, args.target_port, args.target_db)
        if source_id["database"] != args.source_db:
            errors.append("source connection selected an unexpected database")
        if target_id["database"] != args.target_db:
            errors.append("target connection selected an unexpected database")
        if target_id["database"] in {PRODUCTION, RECONSTRUCTION}:
            errors.append("live target identity points to a protected source schema")
        if source_id["account"] == target_id["account"]:
            errors.append("source and target use the same MariaDB account")
        source_grants = mariadb_query(args.client, args.source_cnf, args.source_host, args.source_port, args.source_db, "SHOW GRANTS FOR CURRENT_USER()").splitlines()
        target_grants = mariadb_query(args.client, args.target_cnf, args.target_host, args.target_port, args.target_db, "SHOW GRANTS FOR CURRENT_USER()").splitlines()
        errors += parse_grants(source_grants, args.target_db, source=True)
        errors += parse_grants(target_grants, args.target_db, source=False)
        if not target_grants:
            errors.append("target grant inventory is empty")
        if source_id["hostname"] == target_id["hostname"] and source_id["server_id"] == target_id["server_id"]:
            # Same-server cloning is allowed only with a different schema and restricted grants.
            if args.source_db == args.target_db:
                errors.append("source and target are the same schema on the same instance")
    except Exception as exc:
        errors.append(f"live MariaDB identity/grant probe failed: {type(exc).__name__}: {exc}")
        source_id = target_id = None

    if source_id and target_id:
        errors += verify_signed_restore(args.restore_receipt, args.restore_signature, args.dba_public_key, args.backup_file,
                                        args.restore_log, target_id, args.client, args.target_cnf, args.target_host,
                                        args.target_port, args.target_db)
        try:
            col_result = mariadb_query(args.client, args.target_cnf, args.target_host, args.target_port, args.target_db,
                                       "SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='archive' ORDER BY ORDINAL_POSITION")
            archive_columns = set(col_result.splitlines())
            if len(archive_columns) != EXPECTED_ARCHIVE_COLUMNS:
                errors.append("target archive column inventory is not exactly 80 columns")
        except Exception as exc:
            errors.append(f"target archive schema probe failed: {type(exc).__name__}: {exc}")
            archive_columns = set()
    else:
        archive_columns = set()

    try:
        with args.diff_csv.open(encoding="utf-8", newline="") as file:
            all_rows = list(csv.DictReader(file))
        rows = [r for r in all_rows if r.get("approval_batch_id") in set(args.batch_id)]
        if not rows:
            errors.append("selected test batch contains no operations")
        if target_id:
            required_privileges = {"SELECT", "UPDATE"}
            if any(r.get("operation_type") == "INSERT" for r in rows):
                required_privileges.update({"INSERT", "DELETE"})
            missing_privileges = required_privileges - scoped_privileges(target_grants, args.target_db)
            if missing_privileges:
                errors.append(f"target account is missing target-schema privileges: {', '.join(sorted(missing_privileges))}")
        errors += validate_operation_rows(rows, set(args.batch_id), archive_columns)
        for index, row in enumerate(rows):
            dt = int(row["dateTime"])
            if row["operation_type"] == "INSERT":
                sql = f"SELECT COUNT(*) FROM archive WHERE dateTime={dt}"
                if int(mariadb_query(args.client, args.target_cnf, args.target_host, args.target_port, args.target_db, sql)) != 0:
                    errors.append(f"target row {dt} already exists; INSERT expected absence")
            else:
                field = row["variable"]
                sql = f"SELECT IF(COUNT(*)=0,'__MISSING__',IF(MAX(`{field}`) IS NULL,'__NULL__',CAST(MAX(`{field}`) AS CHAR))) FROM archive WHERE dateTime={dt}"
                raw = mariadb_query(args.client, args.target_cnf, args.target_host, args.target_port, args.target_db, sql)
                if raw == "__MISSING__":
                    current = "__MISSING__"
                elif raw == "__NULL__":
                    current = None
                else:
                    try:
                        current = json.loads(raw)
                    except json.JSONDecodeError:
                        current = Decimal(raw)
                expected = json.loads(row["production_value"])
                if not same(current, expected):
                    errors.append(f"target expected-old mismatch at {dt} {field}")
    except Exception as exc:
        errors.append(f"diff/state preflight failed: {type(exc).__name__}: {exc}")

    if errors:
        print("BLOCKED — no database writes were performed")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"PREFLIGHT VALID — {len(rows)} selected operations, read-only checks only; no migration was applied")
    print(f"Target identity: {target_id['hostname']}:{target_id['port']} server_id={target_id['server_id']} db={target_id['database']} account={target_id['account']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
