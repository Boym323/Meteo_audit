#!/usr/bin/env python3
"""Pass through mariadb-dump SQL while hashing per-table INSERTs and row counts.

No SQL is interpreted or changed. Record mode is used between dump and import;
verify mode consumes a second deterministic target dump and compares it with the
successful stream receipt. A receipt is evidence of this copy only, never a backup.
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

CREATE_RE = re.compile(rb'^\s*CREATE\s+TABLE\s+`((?:``|[^`])+)`', re.I)
INSERT_RE = re.compile(rb'^\s*INSERT\s+INTO\s+`((?:``|[^`])+)`', re.I)
UNSAFE_RE = re.compile(rb'^\s*(?:CREATE\s+(?:DATABASE|TRIGGER|VIEW|PROCEDURE|FUNCTION|EVENT)|DROP\s+(?:DATABASE|TABLE|VIEW|TRIGGER|PROCEDURE|FUNCTION|EVENT)|USE\s+|ALTER\s+|RENAME\s+|TRUNCATE\s+|DELETE\s+|UPDATE\s+|REPLACE\s+|LOAD\s+DATA|CALL\s+|LOCK\s+TABLES)', re.I)


def count_insert_tuples(statement):
    match = re.search(rb'\bVALUES\b', statement, re.I)
    if not match:
        raise ValueError('INSERT statement has no VALUES clause')
    data = statement[match.end():]
    quote = None
    escaped = False
    depth = 0
    rows = 0
    for byte in data:
        ch = chr(byte)
        if quote is not None:
            if escaped:
                escaped = False
                continue
            if ch == '\\':
                escaped = True
            elif ch == quote:
                quote = None
            elif quote == '`' and ch == '`':
                quote = None
            continue
        if ch in ("'", '"', '`'):
            quote = ch
        elif ch == '(':
            if depth == 0:
                rows += 1
            depth += 1
        elif ch == ')':
            depth -= 1
            if depth < 0:
                raise ValueError('unbalanced tuple parentheses')
    if quote is not None or depth != 0 or rows == 0:
        raise ValueError('malformed or multiline INSERT statement')
    return rows


def read_stream(expected_tables, emit=True):
    stream_hash = hashlib.sha256()
    data_hashes = {name: hashlib.sha256() for name in expected_tables}
    row_counts = {name: 0 for name in expected_tables}
    create_tables = set()
    byte_count = 0
    pending_insert = bytearray()
    pending_table = None
    for line_no, line in enumerate(sys.stdin.buffer, 1):
        byte_count += len(line)
        stream_hash.update(line)
        if UNSAFE_RE.match(line):
            raise ValueError(f'forbidden database-switch statement at line {line_no}')
        cm = CREATE_RE.match(line)
        if cm and pending_table is None:
            name = cm.group(1).replace(b'``', b'`').decode('utf-8')
            if name not in data_hashes:
                raise ValueError(f'unexpected or schema-qualified CREATE TABLE {name!r}')
            if name in create_tables:
                raise ValueError(f'duplicate CREATE TABLE {name!r}')
            create_tables.add(name)
        if pending_table is not None:
            pending_insert.extend(line)
            if line.rstrip().endswith(b';'):
                row_counts[pending_table] += count_insert_tuples(pending_insert)
                data_hashes[pending_table].update(pending_insert)
                pending_insert.clear()
                pending_table = None
        else:
            im = INSERT_RE.match(line)
            if im:
                name = im.group(1).replace(b'``', b'`').decode('utf-8')
                if name not in data_hashes:
                    raise ValueError(f'unexpected or schema-qualified INSERT target {name!r}')
                pending_table = name
                pending_insert.extend(line)
                if line.rstrip().endswith(b';'):
                    row_counts[name] += count_insert_tuples(pending_insert)
                    data_hashes[name].update(pending_insert)
                    pending_insert.clear()
                    pending_table = None
        if emit:
            try:
                sys.stdout.buffer.write(line)
            except BrokenPipeError:
                raise ValueError('downstream MariaDB import closed its input')
    if pending_table is not None:
        raise ValueError('input ended inside a multiline INSERT statement')
    if emit:
        sys.stdout.buffer.flush()
    if create_tables != set(expected_tables):
        missing = sorted(set(expected_tables) - create_tables)
        extra = sorted(create_tables - set(expected_tables))
        raise ValueError(f'CREATE TABLE inventory mismatch; missing={missing}, extra={extra}')
    return {
        'create_table_count': len(create_tables),
        'table_list': list(expected_tables),
        'exact_row_counts': row_counts,
        'insert_sha256_by_table': {k: v.hexdigest() for k, v in data_hashes.items()},
        'stream_sha256': stream_hash.hexdigest(),
        'stream_bytes': byte_count,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--mode', choices=('record', 'verify'), required=True)
    ap.add_argument('--tables', nargs=80, required=True)
    ap.add_argument('--receipt', type=Path, required=True, help='record: pending receipt output; verify: expected receipt')
    ap.add_argument('--source-identity', default='')
    ap.add_argument('--target-identity', default='')
    args = ap.parse_args()
    if len(set(args.tables)) != 80 or 'archive' not in args.tables or not all(t == 'archive' or t.startswith('archive_day_') for t in args.tables):
        ap.error('exactly 80 unique archive/archive_day_* tables are required')
    started = datetime.now(timezone.utc).isoformat()
    try:
        result = read_stream(args.tables, emit=args.mode == 'record')
        finished = datetime.now(timezone.utc).isoformat()
        if args.mode == 'record':
            receipt = {
                'schema': 'loucka-stream-copy-receipt-v2',
                'receipt_type': 'direct_stream_copy_evidence',
                'is_backup': False,
                'is_backup_receipt': False,
                'is_restore_receipt': False,
                'source_identity': args.source_identity,
                'target_identity': args.target_identity,
                'started_at_utc': started,
                'finished_at_utc': finished,
                **result,
            }
            args.receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
            return 0
        expected = json.loads(args.receipt.read_text())
        fields = ('create_table_count', 'table_list', 'exact_row_counts', 'insert_sha256_by_table')
        mismatches = [field for field in fields if result[field] != expected.get(field)]
        if mismatches:
            raise ValueError('target dump differs from source stream receipt: ' + ', '.join(mismatches))
        print(json.dumps({
            'mode': 'target_stream_verified',
            'tables': result['create_table_count'],
            'per_table_rows_and_insert_sha256': 'MATCH',
            'source_stream_sha256': expected['stream_sha256'],
            'target_redump_stream_sha256': result['stream_sha256'],
        }, sort_keys=True))
        return 0
    except Exception as exc:
        print('STREAM_COPY_CHECK_FAILED: ' + str(exc), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
