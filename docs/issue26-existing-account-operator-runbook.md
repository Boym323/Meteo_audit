# Historical single-account operator runbook — superseded

This 2026-11-23 procedure instructed operators to reuse `loucka_audit` and
avoid new SQL identities. It is superseded by the later least-privilege
account-separation plan in
[`archive-sync-dba-unified-pr106-pr107.md`](archive-sync-dba-unified-pr106-pr107.md)
and `sql/admin/2026-11-29-staged/`. Do not use its single-account assumptions
or prior GRANT commands. The effective account grants observed 2026-11-29 are
broader than this historical procedure assumed.

Use the existing MariaDB infrastructure. Provision and switch dedicated API,
preview, sync, reconcile, and audit-import identities only after explicit
approval of the exact account/grant diff and service cutover. Never grant an
application identity `GRANT OPTION`, and never modify original production
meteorological values.

The owner decision at
[`issue26-owner-decision-ignore-backups.md`](issue26-owner-decision-ignore-backups.md)
also excludes DB/PBS backup checks and restore tests; these are not required.
