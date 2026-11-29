# Unified DBA sequence for archive-sync PR #106 and #107

Status: operator procedure only. No live DDL, accounts, grants, service, or
measurement was changed by this PR review.

The changes share canonical v1 tables. Apply the PR #106 schema once; do not
recreate its cursor/audit/verification tables or duplicate source-reader and
reconcile identities for PR #107. PR #107 adds three v2 tables and one
dedicated writer identity only after the v2 bounded-scan follow-up is accepted.

## Stage 0: read-only preflight

As DBA, record server version, `@@hostname`, `@@port`, free data volume,
`SHOW TABLE STATUS` engine for the target `archive`, and current grants for the
existing API, v1 writer, RH preview, pressure preview, reconcile, and audit
import identities. Do not print passwords or password hashes. Confirm there
is no application-account `GRANT OPTION` and identify the exact approved
source host for every service. Compare proposed table definitions against
existing objects before any `CREATE TABLE`.

## Stage 1: PR #106 shared base

1. Install the canonical `archive_sync_cursor`, `archive_sync_audit`, and
   `archive_sync_verification` definitions once in `loucka_reconstruction`;
   retain all existing rows and v1 cursor values.
2. Apply PR #106's staged dedicated identities/grants for the API, RH preview,
   v1 source reader/writer, reconcile, and audit imports only after confirming
   each consumer and its exact table/column needs. The API remains SELECT-only.
3. Verify `SHOW GRANTS` for each account and prove write attempts against
   `archive`, `WeeWX`, and approval fields are denied where they are not
   explicitly required. No service is switched during this stage.

## Stage 2: PR #107 v2 objects and writer

Do not apply this stage until bounded full-scan implementation/tests are
accepted and DEV cutover is separately approved. Reuse PR #106's source-reader
identity. Do not alter the v1 writer identity. Create only the v2 cursor,
conflict ledger, and cycle tables from
`sql/migrations/proposed_archive_sync_split_v2.sql`, all InnoDB. Seed only the
v2 cursor at the migration's protected fence. Create a distinct
`loucka_archive_v2_writer` at the exact target host.

Grant it only source `SELECT`; target archive `SELECT,INSERT`; `SELECT` on the
canonical v1 cursor; column-limited `UPDATE` on the v2 cursor; `SELECT,INSERT`
on canonical audit and verification; `SELECT,INSERT` on v2 ledger and cycle;
and column-limited updates to ledger `last_seen_utc`, `last_seen_cycle_id`,
`observations`. It receives no `DELETE`, DDL, approval/status updates,
`GRANT OPTION`, or access to the API credential. The exact executable GRANT
statements remain in the migration and must be adapted only for the approved
literal account host.

## Rollback and validation

If preflight fails, stop before DDL. If post-DDL schema/grant validation fails,
stop the candidate service and remove only newly created v2 objects/account
after evidence is exported/reviewed. Never drop or truncate PR #106's shared
tables, never remove v1 history, and never delete an inserted archive row as
part of automatic rollback. Use the existing MariaDB backup/restore process;
do not create a second database-backup path.

After each stage, retain the SQL transcript with secrets redacted, schema
checksums, `SHOW GRANTS` output, object engines, row-count/content hashes for
preexisting evidence, and the approved rollback point. This document is not
authorization to run DDL or switch service accounts.
