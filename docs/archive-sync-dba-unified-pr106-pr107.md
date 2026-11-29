# Unified DBA sequence for archive-sync PR #106 and #107

Operator procedure only. PR #106 (`a7826cb`) and PR #107 (`57bd1d0`, updated
base head `bc29ccb`) are merged to `main` at `976d314`; CI passed on both the
combined PR branch and the merge commit. This is source-code approval only:
none of these database migrations, grants, credentials, or service cutover
steps has been applied. Use the existing MariaDB infrastructure and
`loucka_reconstruction`; do not provision another MariaDB instance or LXC.
Exact DDL/grant diffs still require explicit approval and a maintenance window.

## Stage 0 — read-only preflight

As DBA, capture server/version, schema/table engines, free DB capacity, current
v1 cursor/evidence row counts and checksums, and `SHOW GRANTS` for the actual
API, RH preview, pressure preview, v1 sync, reconcile, audit import and
candidate v2 identities. Do not display passwords or password hashes. Confirm
exact source and target host matching, active roles, absence of inherited or
global `GRANT OPTION`, and no other v1 writer process. Compare all proposed
objects with existing names before any CREATE.

The current shared `loucka_web_ro` credential is consumed by the API, RH
preview, v1 sync and weekly/monthly reconcile units. The archive target uses
the legacy `loucka_audit` identity. Five audit CLIs also read database
configuration: `build_authoritative_statistical_readiness.py`,
`build_reconstruction_operation_registry.py`,
`build_value_level_source_concordance.py`,
`capture_historical_source_inventory.py`, and
`reconcile_historical_registry_2018.py`. Migrate each consumer to its scoped
credential before revoking any legacy grant; do not change these principals
blindly.

## Stage 1 — shared base from PR #106 on existing MariaDB

1. Inspect current objects read-only. Apply PR #106
   `sql/migrations/proposed_archive_sync_v1.sql` to the existing server only
   after approval and only for absent objects. Preserve existing rows/cursor
   state. All tables must be InnoDB. Production `archive` is out of scope.
2. Apply PR #106 API/preview grants as approved. Keep the public API
   SELECT-only. Defer staged sync grants until Stage 2 below; neither sync
   account receives direct archive `INSERT`, `UPDATE`, or `DELETE`.
3. Run the read-only grants/schema attestations and denied-operation tests.
   Do not switch any service in this stage.

## Stage 2 — protected routines and unified PR #106 Stage 3 grants

Requires review acceptance and explicit approval of the exact DDL/grant diff
and service cutover. If the v1 protected procedure is not already present and
validated in `loucka_reconstruction`, apply its
exact approved timestamp
allowlist and `proposed_gw3000_frozen_insert_guard.sql`; this creates the v1
definer procedure required by the v1 writer. Then apply PR #107
`sql/migrations/proposed_archive_sync_split_v2.sql`, which adds exactly five
InnoDB tables: FAST cursor, HISTORY cursor, conflict ledger, cycle evidence,
and immutable cycle-conflict links.
It seeds only the two v2 cursors. It does not modify the v1 cursor or shared
evidence.

Apply `sql/migrations/proposed_archive_sync_split_v2_guard.sql` as DBA. It
creates a new locked definer account with source `SELECT` and target archive
`INSERT`, plus `gw3000_insert_split_v2(timestamp)`. The routine enforces the
historical fence and copies from source; the v2 runtime never receives direct
archive `INSERT`. If the definer already exists, stop and inspect its identity
and grants instead of reusing it.

After the schema and protected routine exist, provision v1, v2 and separately
scoped `loucka_archive_reconcile_source_ro` / `loucka_archive_reconcile_target_ro`
identities and apply the single canonical grant
set in PR #106 `sql/admin/2026-11-29-staged/03-sync-and-reconcile-grants.sql`.
Set secrets out-of-band and replace host placeholders privately. V1 and v2
writers receive only `EXECUTE` on their respective protected insert procedures,
never direct archive `INSERT`. No application identity receives `GRANT OPTION`,
DDL, archive UPDATE/DELETE, or ledger approval/resolution writes.

The reconciler gets SELECT on both archive connections, shared evidence and all
five v2 tables. Keep source and target connections separately scoped. Weekly
reconciliation reads target MAX through the target connection. Reports expose
`source_only_backlog`, `integrity_status`, and unresolved `conflict_status`
independently; integrity PASS does not approve or resolve a conflict.

Apply the PR #106 Stage 3 file exactly once; do not execute duplicate grants
from comments in other migrations. Synthetic MariaDB integration tests in CI
validate the procedures and narrowed runtime grants; no persistent test server
is required.

Apply `sql/admin/2026-11-29-staged/04-audit-import-grants.sql` only after its
four audit tables exist and the DDL/grant diff is approved. It separates the
read-only `loucka_audit_source_ro` identity from `loucka_audit_import`, whose
only writes are to audit evidence/registry progress. Keep both legacy accounts
until the listed services and CLIs have been moved and checked. A later
`REVOKE` of old excess privileges is a separate approved change.

Final grant validation also applied the actual PR #106 Stage 3 SQL alongside
the v1/v2 DDL and protected routines on an ephemeral networking-disabled
MariaDB 11.8.9 instance. The SQL applied successfully; direct archive INSERT
was denied for both runtime writers, source and target reconcile identities
could not read across their respective schema boundary, and target SELECT on
v2 evidence succeeded. The temporary instance and data directory were removed.

## DBA command sequence for the approved change window on existing MariaDB

Use a private DBA option file (`chmod 0600`) and a private rendered copy of
Stage 3. Resolve every `<...>` account-host/password placeholder out-of-band;
never put the rendered file, credentials or hashes in Git, tickets or shell
history. Stop if an identity already exists or any schema/engine/grant check
differs from the reviewed plan.

The v1 timestamp allowlist and frozen procedure commands below are conditional:
run them only if preflight confirms the exact table/procedure is absent. If
present, inspect its definition, contents, definer and grants; do not replace an
existing object until its equivalence is attested.

```sh
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/admin/2026-11-29-staged/00-readonly-preflight.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/migrations/proposed_archive_sync_v1.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/migrations/proposed_gw3000_authorized_timestamps.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/migrations/proposed_gw3000_frozen_insert_guard.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/migrations/proposed_archive_sync_split_v2.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/migrations/proposed_archive_sync_split_v2_guard.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/admin/2026-11-29-staged/01-audit-schema.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < sql/admin/2026-11-29-staged/02-api-and-preview-grants.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < /secure/path/rendered-03-sync-and-reconcile-grants.sql
mariadb --defaults-extra-file=/secure/path/dev-dba.cnf < /secure/path/rendered-04-audit-import-grants.sql
```

The first command is read-only. The remaining commands are proposed DDL/grants
and are not authorized by this PR alone. After each migration, run the exact
schema/engine checks and `SHOW GRANTS` for `loucka_archive_source_ro`, both
writer accounts, and the two reconcile accounts. Confirm the reconcile source
identity can read only source `archive`, the reconcile target identity can read
only target `archive` plus evidence, neither writer has direct archive INSERT,
and no application user or active role has `GRANT OPTION`. Then run the isolated
negative-operation checks before installing unit files.

Do not reapply a v1 allowlist, guard or table object if the preflight shows it
already exists; inspect exact row counts, hashes, procedure definer and grants
and continue only after the DBA attests that state. The frozen timestamp
allowlist is not a source of approval for any other date or estimate.

## DEV service cutover

1. In the approved maintenance window, capture current cursor/evidence counts
   and hashes. Stop and mask `loucka-archive-sync.timer` and
   `loucka-archive-sync.service`. Confirm no v1 process remains and its shared
   advisory lock is free; investigate any live session instead of continuing.
2. Install the reviewed PR #107 code, disabled FAST/HISTORY unit files and
   mode-0600 credentials. Run `systemctl daemon-reload`, verify unit contents,
   and confirm both v2 timers remain disabled.
3. Run FAST preview and HISTORY preview. Start each v2 service once under the
   restricted v2 writer, one at a time. Run weekly reconciliation with the two
   separate read-only connections. Verify inserts, cursor/evidence atomicity,
   integrity status, backlog and conflict status independently.
4. If those checks pass, enable/start
   `loucka-archive-sync-v2.timer` and
   `loucka-archive-sync-v2-history.timer`. Confirm the v1 service remains
   masked, inspect service/timer health and monitor at least one full historical
   window. Do not close conflicts or approve estimates as part of archival.
5. Rollback by stopping/disabling both v2 timers/services, verifying no v2
   process or shared lock remains, preserving all v2 evidence, restoring the
   prior DEV release/unit files and the saved credentials, and leaving v1
   masked until the original v1 conflict is explicitly reviewed. Do not delete
   archive rows or v2 evidence during rollback.

## Validation and rollback

Before running a service, verify engines, column/index definitions, cursor
fences, procedure `DEFINER`/`SQL SECURITY DEFINER`, exact grants, capacity, and
shared v1 evidence hashes. Test both lanes under the restricted v2 identity.
Any failed check blocks activation.

Rollback stops/disables both v2 timers/services first, verifies no process or
advisory lock, preserves v2 ledger and cycle evidence, revokes the new v2
identity, and drops only its routine, locked definer and five v2 tables after
review. It never deletes archive rows and never removes v1 cursor or shared
evidence. Rollback is limited to the specifically changed grants, credentials,
units, and approved audit import/cycle using its own transactional rollback.
No database backup or restore is part of this runbook. This file does not
itself authorize DDL, grants, import, or service activation.
