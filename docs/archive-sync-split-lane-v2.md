# Archive sync v2 split-lane design and cutover plan

Status: implementation proposal in a separate branch/PR. No production or DEV
MariaDB schema, account, cursor, service, archive row, or measurement was changed.

## Source-side change provenance

The source changes documented in [Meteo_audit PR #106](https://github.com/Boym323/Meteo_audit/pull/106)
and its `docs/archive-sync-conflict-response-2026-11-29.md` cannot currently be attributed. The retained report records 390 disjoint
timestamps where source archive fields became non-NULL while target fields
remained NULL; the active set has eight fields. The target rows still match the
prior insert audit, which proves target-side consistency only. The remote
MariaDB server has binary logging and general logging disabled, no archive
triggers or schema events were present, and the available account could not
read binary logs. No WeeWX service or retained WeeWX log was found on this LXC;
the reviewed local synchronizer/API paths contain no source `archive` update
writer. Sensor-outage timing therefore cannot be correlated with these fills.
No evidence establishes whether a fill was a sensor recovery, derived value,
reconstruction, or approved repair. Treat all affected observations as
unclassified and unapproved; this synchronizer never resolves or publishes
them.

## Runtime contract

- v2 has its own `gw3000-split-v2` cursor, seeded only by the reviewed DBA
  migration at the strict protection fence. Existing v1 cursors are untouched.
- Every cycle takes the same MariaDB named lock (`loucka_archive_insert_sync`) as the v1 writer, verifies InnoDB and session transaction settings, reads one consistent source snapshot,
  and examines the full post-fence interval. A delayed source row cannot age out
  of a rolling 24-hour comparison window.
- An exact existing target row is a no-op. An absent target timestamp is
  insertable only when all 80 source columns pass schema/unit/interval checks.
  Any differing existing timestamp, malformed row, or duplicate source key is
  recorded as a conflict. No archive `UPDATE`, `REPLACE`, or `DELETE` exists.
- Conflicts are inserted in the immutable-key ledger with full source and target
  row JSON, SHA-256 hashes, first/last observation timestamps, original reason,
  and default `UNAPPROVED`/`OPEN` states. Repeat sightings update only last-seen,
  observation count, and cycle linkage. No timer expires a conflict.
- Historical conflicts do not gate independent source-only inserts. If the
  ledger, transaction, archive postimage verification, verification manifest,
  cycle evidence, or cursor compare-and-swap fails, the transaction rolls back.
- At most 100 new rows are inserted per transaction. An unfinished insert
  backlog leaves the cursor at the last handled insert; the next cycle resumes
  from the same persistent source interval. Conflict rows at any later time in
  the captured source snapshot are recorded atomically in the ledger.
- Each transaction binds archive inserts, per-row insert audit, target
  postimage SHA-256, conflict set SHA-256, cycle record, and cursor update.
  Before commit and on restart, validation checks the cycle, target postimage, audit rows,
  conflict ledger rows, verification record, and cursor before permitting more
  writes. Uncertain state halts writes.
- The insert audit and conflict ledger are metadata with queryable JSON fields;
  no SQLite database or ZIP is stored as a MariaDB BLOB.

## Monitoring

`scripts/archive_sync_split_monitor.py` is read-only and reports source-only
backlog, cursor and update time, open conflict count, oldest unresolved
conflict, last successful insert, last v2 cycle, and the status/mtime of the
periodic and full reconcile evidence files. It requires the separately
restricted source-read and target-read credentials. An absent/unreadable
reconciliation evidence file is surfaced explicitly.

Use `python scripts/archive_sync_split_cli.py preview` for a full post-fence,
read-only comparison and hash/count summary. It requires an already seeded v2
cursor but does not seed or change it. `run-once` is the only command that
performs a transaction; it must not be run until the migration and explicit
DEV cutover approval are in place. The separate monitor command is read-only.

Recommended alert thresholds: backlog > 0 for 15 minutes; cursor age > 15
minutes while source measurements advance; any new conflict; oldest open
conflict > 24 hours; no successful insert during a period with source-only
backlog; or reconcile evidence older than its configured schedule. Conflicts
are alerts for review, never an instruction to change a value.

## DBA migration safety

`sql/migrations/proposed_archive_sync_split_v2.sql` is proposal-only. Before
applying it in DEV, the DBA must:

1. Confirm target schema is `loucka_reconstruction`, all five v2 tables are
   absent or exactly match the proposed definitions, and each is InnoDB.
2. Confirm free space can accommodate at least 2x the estimate of ledger JSON
   plus index overhead and 100 inserted archive rows per transaction.
3. Confirm the application identity has no global/schema `GRANT OPTION`, no
   `UPDATE`/`DELETE` on either archive table, and only the column-limited ledger
   updates shown in the SQL. Use an exact approved source host.
4. Apply DDL and grants as a separate DBA change. The migration seeds only the
   new v2 cursor and does not change or copy the existing cursor.
5. Run read-only schema/grant checks and transaction tests before deploying the
   runtime. If schema or grants fail validation, stop and roll back only the
   newly created v2 tables/account; never touch v1 tables.

The rollback SQL in the migration removes only the v2 tables. Before rollback,
stop v2 and export/query-review the v2 ledger and cycle evidence. It does not
delete archive rows; inserts remain in the reconstruction database and require
an explicit owner-reviewed recovery plan. No automatic rollback deletes
meteorological rows.

## DEV cutover / backlog recovery

1. Obtain specific approval for the migration file, dedicated v2 account,
   versioned DEV deployment, and a maintenance window. This PR alone does not
   authorize DDL, permission changes, service changes, or live sync.
2. Preserve the existing v1 unit, timer, cursor, and binaries. Use the existing
   MariaDB backup process; do not create a second backup mechanism. Record its
   restore point and the current unit state.
3. DBA applies v2 DDL/grants in DEV and verifies every table engine, cursor
   fence, and exact `SHOW GRANTS` output. The API account receives no new rights.
4. Deploy this source in a versioned release while v1 remains intact. Run
   `python scripts/archive_sync_split_cli.py preview` against DEV and inspect
   counts/hashes. Initial
   v2 scan adds the extant historical conflicts to the ledger as
   `UNAPPROVED`/`OPEN`; it does not approve or rewrite them.
5. Before any v2 write, disable and stop the v1 timer, stop the v1 service, and verify no v1 process or writer lock remains. Do not rely on the named lock alone: it serializes simultaneous writers but cannot prevent alternating timer runs. Keep v1 unit files and cursor intact. Enable the v2 timer in DEV only after approval. v2 inserts source-only rows
   in atomic batches of up to 100 while retaining all conflict evidence. Watch
   backlog, cursor age, ledger count/oldest conflict, insert time, and reconcile
   results. Re-run the monitor after a process restart and verify the last cycle
   check passes.
6. Compare all rows inserted by v2 with their immutable audit JSON and hashes;
   compare all recorded conflicts with source/target snapshots. Check repeated
   cycles produce no duplicate archive rows/audits and that the v1 cursor is
   byte-for-byte unchanged.
7. DEV rollback: stop v2, preserve v2 ledger/cycle data, restore the previous
   DEV unit/release, and leave both cursors untouched. Do not restart v1 in a
   way that skips or rewrites any rows; investigate its own fail-closed state.
8. Production requires a separate change approval and maintenance window after
   DEV evidence is accepted. This PR does not perform it.

## MariaDB regression test

Run `scripts/test_archive_sync_split_mariadb.sh` where local MariaDB binaries
and `/opt/meteo-audit/.venv` are installed. It starts an isolated temporary
server on a private Unix socket and deletes only that temporary datadir when
finished. CI runs the same integration tests against an ephemeral MariaDB
11.8 service. Covered cases: NULL-vs-non-NULL conflict with a safe concurrent
insert; duplicate source timestamp; two simultaneous runners; process restart
and replay; trigger-induced pre-commit failure; and killing a MariaDB
transaction connection to verify InnoDB rollback.

The separate PR does not alter Meteo_audit PR #106, any production web/API
configuration, WeeWX, source archive values, or any meteorological approval
state.

## Remaining deployment gates (review hardening)

The legacy periodic/full reconciliation must accept both v1 and v2 audit and verification evidence before cutover. Do not interpret a v2 insert as an orphan. Validate actual installed reconciliation scripts and unit definitions on DEV; these local files were not available to this GitHub-only review. A source and target credential must remain separated as required by the unified #106/#107 DBA plan. Measure complete scans at realistic 1/6/12-month volumes before choosing a timer interval. If scans exceed the operational budget, implement a bounded incremental lane plus durable historical reconciliation checkpoint; never let historical conflicts age out. No live deployment is authorized by this review.
