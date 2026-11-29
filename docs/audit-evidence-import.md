# Structured audit-evidence import

`scripts/import_audit_evidence.py` imports three local evidence sources into separate InnoDB audit tables in `loucka_reconstruction`: the final operation manifest, the concordance SQLite's typed rollups/meta/per-timestamp evidence, and all seven output arrays from the statistical readiness JSON. Its JSON columns are queryable metadata; it does not store an SQLite/ZIP/SQL file as a binary payload and never targets `archive` for writes.

Run a source preflight without any DB connection:

```sh
python3 scripts/import_audit_evidence.py migration /protected/path/FINAL_MIGRATION_MANIFEST_20261117.jsonl
python3 scripts/import_audit_evidence.py concordance /protected/path/historical_value_concordance.sqlite
python3 scripts/import_audit_evidence.py readiness /protected/path/STATISTICAL_READINESS_CURRENT.json
```

The manifest preflight requires exactly 92,664 unique operation IDs, 92,366 `QUARANTINE` and 298 `ALREADY_APPLIED`; source SHA-256 is recorded. Concordance iteration opens SQLite read-only, checks/decompresses each timestamp evidence object, and preserves its original fields and states. Readiness retains each original record, output kind, period, variable, unit and readiness label. A hash is calculated from the canonical full source object. Duplicate natural keys or inconsistent manifest totals abort before DB connection.

Before `--apply`, the DBA must compare source natural keys and full content against every existing audit/reconstruction ledger and record which rows are already represented. The importer enforces idempotence within these new dedicated tables; it cannot prove that an older table does not already represent the same evidence. If any pre-existing equivalents are found, import only the confirmed missing set or revise the staged importer to link the existing records. Do not proceed until this comparison is complete.

`--apply` additionally needs the DBA-created schema, the dedicated importer grants, and `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD` from a secret manager. It inserts in bounded transactions; each chunk then compares the complete natural-key set and per-record SHA-256 in MariaDB. Re-running is idempotent: existing identical hashes are retained, while any same-key/different-content record aborts. A partial run remains marked `IMPORTING`; rerun after fixing the blocker or have the DBA roll back only that import ID. Do not set an approval state or update any meteorological measurement. An auditor can query by `import_id`, `final_status`, `approval_status`, timestamp, variable, period and readiness; JSON fields preserve the remaining original evidence.

Expected rows: 92,664 migration operations; 1,696,917 concordance evidence rows (1,695,104 timestamps, 1,800 field rollups and 13 metadata entries); 60,086 readiness rows; 1,849,667 total. These are expected source counts, not a claim of database import. A server-side capacity measurement and DDL validation are required before apply. Rollback is a DBA action deleting child rows by exact import ID and then its registry row, inside a reviewed transaction where supported; preserve the import SHA/receipt. Never use broad deletes.
