# DBA-run stages

These scripts are proposals, not executed migrations. Run only from an authorized DBA session after the stage-specific preconditions pass. Replace host/secret placeholders privately; never commit the rendered script. Confirm each new account name/host does not already exist; `CREATE USER` intentionally fails instead of silently reusing an account with unknown excess grants. No application identity receives `GRANT OPTION`.

0. `00-readonly-preflight.sql`: record server version, table/column definitions, and existing audit-ledger footprint. In a private DBA session, inspect grants for the exact legacy identities. On the MariaDB host, run `df -B1 <datadir-filesystem>` and `df -i <datadir-filesystem>`; consult quota, binlog/replica and backup/restore headroom. INFORMATION_SCHEMA `DATA_FREE` is not filesystem free space. Retain this evidence privately.
1. `01-audit-schema.sql`: validate exact DDL on an isolated MariaDB instance. Expected data is about 1.85 million structured rows; SQL/JSON fields preserve source metadata, not binary source files.
2. `02-api-and-preview-grants.sql`: provision separate `SELECT` identities. API gets `archive` and the 45 existing `archive_day_*` tables. RH preview only reads `archive`. The pressure preview uses a file and gets no DB account.
3. `03-sync-and-reconcile-grants.sql`: run only after PR #107's five v2 tables and protected v2 procedure have been installed. It is the single grant source for v1 writer, v2 writer, source reader and separate source/target read-only reconcile accounts. Both sync writers use protected procedures and have no direct `INSERT` on `archive`. The target reconciler gets SELECT on the five v2 evidence/cursor tables. Do not separately apply commented grant examples from PR #107 migrations.
4. `04-audit-import-grants.sql`: importer gets only SELECT/INSERT/limited registry UPDATE on the four isolated audit-evidence tables. It has no DELETE, DDL, or GRANT privilege.
5. After each principal is independently configured and verified, cut over one service at a time. Retain the old credential until a successful soak. Revoke its old grants only after enumerating every consumer and preserving exact private `SHOW GRANTS` for rollback.

## Required checks and rollback

Before a stage: record MariaDB version/schema definitions, run the stage on an isolated clone, check account source-host matching, verify only expected effective grants, and confirm DB-server capacity (LXC free disk is irrelevant). Save the pre-change schema/grants securely. DDL auto-commits; rollback is a separately reviewed drop of only the newly introduced audit tables, after confirming no rows or external FK dependents. Account rollback restores the private pre-change grants/config and reverts only the relevant service drop-in. Never change archive rows, WeeWX, API measured data, or approval statuses.

API/RH cutover: create distinct mode-0600 secret files through the secret manager, point only the intended systemd service to its own file, verify local/public API endpoints and preview readiness, then compare effective grants. Roll back the specific EnvironmentFile/drop-in and restart only that service in an approved window. Sync source/target credentials and reconcile credentials are migrated separately; the current shared API file remains until then.

No migration is ready to execute until the DBA confirms the destination schema, service source hosts, isolated DDL result, import capacity, and a rollback owner. The current LXC has no usable DBA credential and no local running MariaDB instance.
