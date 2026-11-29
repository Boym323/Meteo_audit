# Historical restore drill — superseded, do not execute

The procedures formerly in this file are not active. The binding owner
decision in [`issue26-owner-decision-ignore-backups.md`](issue26-owner-decision-ignore-backups.md)
dated 2026-11-23 places MariaDB/PBS backup creation, inspection, and restore
testing outside project scope. Do not create an instance, run this drill, or
make restore evidence a completion blocker.

Synthetic isolated MariaDB integration tests in CI remain permitted. They test
transaction and audit behavior on fabricated fixtures, not database backup
recovery. Individual approved changes still require an explicit transaction,
append-only evidence, and a specific rollback plan.
