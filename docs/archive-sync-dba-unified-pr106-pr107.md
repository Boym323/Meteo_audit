# Unified DBA sequence for archive-sync PR #106 and #107

Operator procedure only. Neither proposal has been applied to a live MariaDB
instance in this review. PR #107 remains open for review; a DEV cutover still
requires its separate approval and maintenance window.

## Stage 0 — read-only preflight

As DBA, capture server/version, schema/table engines, free DB capacity, current
v1 cursor/evidence row counts and checksums, and `SHOW GRANTS` for the actual
API, RH preview, pressure preview, v1 sync, reconcile, audit import and
candidate v2 identities. Do not display passwords or password hashes. Confirm
exact source and target host matching, active roles, absence of inherited or
global `GRANT OPTION`, and no other v1 writer process. Compare all proposed
objects with existing names before any CREATE.

## Stage 1 — shared base from PR #106

1. Apply PR #106's `archive_sync_cursor`, `archive_sync_audit`, and
   `archive_sync_verification` definitions once. Preserve any existing rows and
   cursor state. All tables must be InnoDB.
2. Apply only PR #106 grants approved for the named consumers. Keep the public
   API SELECT-only. Do not grant the v1 sync account direct archive
   INSERT/UPDATE/DELETE; its approved protected routine remains the archive
   write path. Do not change another tool's account to accommodate v2.
3. Run the read-only grants/schema attestations and denied-operation tests.
   Do not switch any service in this stage.

## Stage 2 — PR #107 schema and routine

Requires review acceptance and explicit DEV cutover approval. Apply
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

Provision a separate `loucka_archive_v2_writer` secret out-of-band for the
exact approved host. Apply the grants shown in the v2 migration after replacing
the host placeholder with the literal host; do not put a password in SQL or Git.
Required application privileges are source/target archive `SELECT`, procedure
`EXECUTE`, column-limited updates to both v2 cursors, `SELECT` on the ledger,
column-limited ledger `INSERT`, updates limited to last-seen fields, and
`SELECT,INSERT` on shared audit/verification plus v2 cycle evidence. Verify
with `SHOW GRANTS` and negative runtime tests that the account cannot write
archive directly or write ledger approval/resolution fields. No application
identity receives `GRANT OPTION`, DDL, archive UPDATE/DELETE, or status writes.

The v2 SQL comments list every grant. This document and the comments are one
stage, not separate grant runs; do not apply duplicated grants. The integration
harness executes the schema, guard routine and narrowed grants against isolated
MariaDB before review.

## Validation and rollback

Before running a service, verify engines, column/index definitions, cursor
fences, procedure `DEFINER`/`SQL SECURITY DEFINER`, exact grants, capacity, and
shared v1 evidence hashes. Test both lanes under the restricted v2 identity.
Any failed check blocks activation.

Rollback stops/disables both v2 timers/services first, verifies no process or
advisory lock, preserves v2 ledger and cycle evidence, revokes the new v2
identity, and drops only its routine, locked definer and five v2 tables after
review. It never deletes archive rows and never removes v1 cursor or shared
evidence. Restore uses existing MariaDB backup infrastructure; do not add a
second backup mechanism. This file does not itself authorize DDL, grants, or
service activation.
