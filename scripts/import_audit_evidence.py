#!/usr/bin/env python3
"""Idempotent, hash-checked importer for reviewed audit evidence.

Default mode is a read-only dry run. Apply requires --apply plus DB_* environment
variables and PyMySQL. It never writes to a meteorological archive table.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import zlib
from pathlib import Path
from typing import Iterator

CHUNK = 500


def file_sha256(path: Path) -> str:
    h=hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda:stream.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj: object) -> bytes:
    return hashlib.sha256(canonical(obj).encode("utf-8")).digest()


def parse_inputs(kind: str, path: Path) -> tuple[str, Iterator[tuple[str, dict]]]:
    source_hash = file_sha256(path)
    if kind == "migration":
        def rows():
            expected = None
            operations = 0
            with path.open(encoding="utf-8") as stream:
                for line_no, line in enumerate(stream, 1):
                    item = json.loads(line)
                    if item.get("record_type") == "manifest_metadata":
                        expected = int(item["expected_operation_count"])
                        continue
                    if item.get("record_type") != "operation":
                        continue
                    key = str(item["operation_id"])
                    if not key or not item.get("final_status"):
                        raise ValueError(f"invalid operation at line {line_no}")
                    operations += 1
                    yield key, item
            if expected is None or operations != expected:
                raise ValueError(f"manifest metadata expected {expected!r} operations, found {operations}")
        return source_hash, rows()
    if kind == "readiness":
        data = json.loads(path.read_text(encoding="utf-8"))
        def rows():
            for output_kind in ("daily", "monthly", "annual", "provenance",
                                "missing_data", "publication_blockers",
                                "reconstruction_recommendations"):
                for item in data[output_kind]:
                    period = item.get("local_day", item.get("period"))
                    variable = item["variable"]
                    yield f"{output_kind}:{period}:{variable}", {
                        "output_kind": output_kind, "period_key": str(period),
                        "variable": variable, "readiness": item.get("readiness"),
                        "unit": item.get("unit"), "metrics": item,
                    }
        return source_hash, rows()
    if kind == "concordance":
        uri = f"file:{path.resolve()}?mode=ro"
        def rows():
            con = sqlite3.connect(uri, uri=True)
            try:
                for period, variable, *rest in con.execute("SELECT * FROM field_rollup"):
                    item = dict(zip(["period", "variable", "target_nonnull", "source_overlap",
                                     "source_exact_match", "source_conflict", "no_source_overlap",
                                     "recovered_source", "source_matched", "restored", "corrected",
                                     "estimated", "conflicting_source", "unclassified", "unresolved",
                                     "invalidated", "original_verified", "target_null_with_source_value"],
                                    [period, variable, *rest]))
                    yield f"field_rollup:{period}:{variable}", {"evidence_kind":"field_rollup",
                        "local_year":int(str(period)[:4]), "local_month":str(period) if len(str(period))==7 else None,
                        "variable":variable, "evidence":item}
                for key, value in con.execute("SELECT key,value FROM snapshot_meta"):
                    yield f"snapshot_meta:{key}", {"evidence_kind":"snapshot_meta","evidence":{"key":key,"value":value}}
                for rec in con.execute("SELECT dateTime,local_year,local_month,target_usUnits,target_interval,comparison_zlib,audit_zlib FROM timestamp_evidence"):
                    ts, year, month, units, interval, comp, audit = rec
                    item = {"dateTime":ts,"local_year":year,"local_month":month,
                            "target_usUnits":units,"target_interval":interval,
                            "comparison":json.loads(zlib.decompress(comp)),
                            "audit":json.loads(zlib.decompress(audit))}
                    yield f"timestamp_evidence:{ts}", {"evidence_kind":"timestamp_evidence",
                        "date_time":ts,"local_year":year,"local_month":month,
                        "target_us_units":units,"target_interval":interval,"evidence":item}
            finally:
                con.close()
        return source_hash, rows()
    raise ValueError(f"unknown input kind: {kind}")


def row_values(kind: str, import_id: int, key: str, item: dict) -> tuple:
    row_hash = digest(item)
    if kind == "migration":
        return (import_id, key, item["dateTime"], item["variable"], item["operation"],
            item["final_status"], item.get("approval_status"), item.get("audit_state"),
            item.get("source_database"), str(item.get("source_time") or "") or None,
            item.get("source_value"), item.get("production_before_value"),
            item.get("reconstruction_or_proposed_value"), str(item.get("units") or "") or None,
            str(item.get("interval") or "") or None,
            item.get("audit_reason") or item.get("decision_reason"), row_hash, canonical(item))
    if kind == "readiness":
        return (import_id,item["output_kind"],item["period_key"],item["variable"],
                item.get("readiness"),item.get("unit"),row_hash,canonical(item["metrics"]))
    ev = item["evidence"]
    return (import_id,item["evidence_kind"],key,
        item.get("date_time"),item.get("local_year"),item.get("local_month"),
        item.get("variable"),item.get("target_us_units"),item.get("target_interval"),
        row_hash,canonical(ev))


def table_spec(kind: str) -> tuple[str, str, tuple[str, ...]]:
    if kind == "migration":
        return ("audit_migration_operation", "import_id,operation_id,date_time,variable,operation,final_status,approval_status,audit_state,source_database,source_time,source_value,production_before_value,proposed_value,units,interval_value,reason,row_sha256,metadata", ("operation_id",))
    if kind == "readiness":
        return ("audit_readiness_result", "import_id,output_kind,period_key,variable,readiness,unit,row_sha256,metrics", ("output_kind","period_key","variable"))
    return ("audit_concordance_evidence", "import_id,evidence_kind,natural_key,date_time,local_year,local_month,variable,target_us_units,target_interval,row_sha256,evidence", ("evidence_kind","natural_key"))


def main() -> int:
    ap=argparse.ArgumentParser()
    ap.add_argument("kind",choices=("migration","concordance","readiness"))
    ap.add_argument("path",type=Path)
    ap.add_argument("--apply",action="store_true",help="write after complete source preflight")
    args=ap.parse_args()
    path=args.path
    if not path.is_file(): ap.error("source file does not exist")
    src_sha, iterator=parse_inputs(args.kind,path)
    # Complete validation/count pass before database connection or any write.
    count=0; seen=set()
    statuses={}
    for key,item in iterator:
        if key in seen: raise SystemExit(f"duplicate natural key in input: {key}")
        seen.add(key); digest(item); count+=1
        if args.kind=="migration":
            status=item["final_status"]
            statuses[status]=statuses.get(status,0)+1
    if args.kind=="migration" and (count!=92664 or statuses.get("QUARANTINE")!=92366 or statuses.get("ALREADY_APPLIED")!=298):
        raise SystemExit(f"migration source totals do not match reviewed manifest: {statuses}")
    print(json.dumps({"kind":args.kind,"source_sha256":src_sha,"rows":count,
                      "status_counts":statuses if args.kind=="migration" else None,
                      "mode":"apply" if args.apply else "dry-run"},sort_keys=True))
    if not args.apply: return 0
    if file_sha256(path)!=src_sha: raise SystemExit("source changed after dry-run; refusing database connection")
    required=("DB_USER","DB_PASSWORD")
    missing=[key for key in required if key not in os.environ]
    if missing: raise SystemExit("missing DB environment variables: "+", ".join(missing))
    try: import pymysql
    except ImportError as exc: raise SystemExit("PyMySQL is required only for --apply") from exc
    conn=pymysql.connect(host=os.getenv("DB_HOST","localhost"),port=int(os.getenv("DB_PORT","3306")),
        user=os.environ["DB_USER"],password=os.environ["DB_PASSWORD"],
        database="loucka_reconstruction",charset="utf8mb4",autocommit=False,
        connect_timeout=5,unix_socket=os.getenv("DB_UNIX_SOCKET"))
    try:
        with conn.cursor() as cur:
            cur.execute("SET SESSION sql_mode=CONCAT_WS(',',@@sql_mode,'STRICT_ALL_TABLES')")
            cur.execute("SELECT VERSION(), @@innodb_page_size")
            version, _=cur.fetchone()
            # Registry insert is idempotent; existing import must match expected count.
            cur.execute("SELECT import_id,expected_rows FROM audit_import_source WHERE source_kind=%s AND source_sha256=UNHEX(%s)",(args.kind,src_sha))
            found=cur.fetchone()
            if found:
                import_id,expected=found
                if int(expected)!=count: raise RuntimeError("stored source row count differs")
            else:
                cur.execute("INSERT INTO audit_import_source(source_kind,source_sha256,source_label,expected_rows,validation_status) VALUES(%s,UNHEX(%s),%s,%s,'IMPORTING')",
                            (args.kind,src_sha,path.name,count))
                import_id=cur.lastrowid
        conn.commit()
        table,cols,key_columns=table_spec(args.kind)
        batch=[]; inserted=0
        _, iterator=parse_inputs(args.kind,path)
        for key,item in iterator:
            batch.append(row_values(args.kind,import_id,key,item))
            if len(batch)>=CHUNK:
                verify_batch(conn,table,cols,key_columns,batch,args.kind)
                inserted+=len(batch)
                with conn.cursor() as cur: cur.execute("UPDATE audit_import_source SET imported_rows=%s WHERE import_id=%s",(inserted,import_id))
                conn.commit(); batch.clear()
        if batch:
            verify_batch(conn,table,cols,key_columns,batch,args.kind)
            inserted+=len(batch)
            with conn.cursor() as cur: cur.execute("UPDATE audit_import_source SET imported_rows=%s WHERE import_id=%s",(inserted,import_id))
            conn.commit()
        if file_sha256(path)!=src_sha: raise RuntimeError("source changed during import; import remains incomplete")
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*),COUNT(DISTINCT row_sha256) FROM {table} WHERE import_id=%s",(import_id,))
            db_count,unique_hashes=cur.fetchone()
            if int(db_count)!=count: raise RuntimeError("post-import row count mismatch")
            cur.execute("UPDATE audit_import_source SET imported_rows=%s,validation_status='COMPLETE' WHERE import_id=%s",(count,import_id))
        conn.commit()
        print(json.dumps({"mariadb_version":version,"import_id":import_id,"verified_rows":int(db_count),"distinct_row_hashes":int(unique_hashes)}))
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def verify_batch(conn, table: str, columns: str, key_columns: tuple[str, ...], batch: list[tuple], kind: str) -> None:
    """Insert missing keys only; compare stored hashes and full JSON evidence."""
    key_start = 1
    expected = {}
    for row in batch:
        key = tuple(row[key_start + i] for i in range(len(key_columns)))
        expected[key] = (row[-2],canonical(json.loads(row[-1])))
    payload_column={"migration":"metadata","readiness":"metrics","concordance":"evidence"}[kind]
    with conn.cursor() as cur:
        clauses=[]; params=[batch[0][0]]
        for key in expected:
            clauses.append('('+' AND '.join(f"{col}=%s" for col in key_columns)+')')
            params.extend(key)
        where=' OR '.join(clauses)
        selected=', '.join((*key_columns,'row_sha256',payload_column))
        cur.execute(f"SELECT {selected} FROM {table} WHERE import_id=%s AND ({where})",params)
        existing={tuple(row[:len(key_columns)]):(bytes(row[-2]),canonical(json.loads(row[-1]))) for row in cur.fetchall()}
        for key,actual in existing.items():
            if key not in expected or actual!=expected[key]:
                raise RuntimeError(f"stored hash/content mismatch for natural key {key}")
        missing=[row for row in batch if tuple(row[key_start+i] for i in range(len(key_columns))) not in existing]
        if missing:
            placeholders=','.join(['%s']*len(batch[0]))
            cur.executemany(f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",missing)
        cur.execute(f"SELECT {selected} FROM {table} WHERE import_id=%s AND ({where})",params)
        actual={tuple(row[:len(key_columns)]):(bytes(row[-2]),canonical(json.loads(row[-1]))) for row in cur.fetchall()}
        if actual!=expected:
            raise RuntimeError("post-insert natural-key or full-content comparison failed")


if __name__=="__main__":
    sys.exit(main())
