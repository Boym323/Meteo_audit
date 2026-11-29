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
- Every cycle takes a MariaDB named lock, reads one consistent source snapshot,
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
  Restart validation checks the latest cycle, target postimage, audit rows,
  conflict ledger rows, verification record, and cursor before permitting more
  writes. Uncertain state halts writes.
- The insert audit and conflict ledger are metadata with queryable JSON fields;
  no SQLite database or ZIP is stored as a MariaDB BLOB.

### Compatibility and writer exclusion

V2 insert and postimage evidence is written to the canonical v1
`archive_sync_audit` and `archive_sync_verification` tables with batch IDs
starting `gw3000-continuous-v2-`. The v2 conflict ledger and cycle table remain
separate. Existing v1 audit rows are neither rewritten nor re-keyed. Before
inserting an absent target timestamp, v2 checks whether any v1 audit already
claims that timestamp; an orphaned legacy audit becomes a conflict, never a
second audit for the same target timestamp. A read-only review of the deployed
v1.2 reconciliation tools confirmed the weekly job's unverified-batch join
matches the `gw3000-continuous-%` prefix, which includes the v2 prefix. The
full monthly reconciler reads all post-fence audit rows by timestamp, validates
one audit per timestamp, checks row JSON/hash and target equality, then checks
verification count, source hash, and target postimage. V2 emits those same
fields and hash semantics. The MariaDB integration test exercises the same
batch/verification join and checks no v2 batch is left unverified. Existing v1
history remains unchanged. The v1 writer's unverified-batch guard also sees
v2 batches; despite this metadata compatibility, v1 must be stopped at cutover
so it does not compete with v2's insert policy.

Both implementations use the shared session advisory lock
`loucka_archive_insert_sync`. A lock test holds it as the v1 writer does and
verifies that v2 fails closed with a zero-second acquisition timeout. The
database lock serializes processes; the cutover still stops the v1 timer so
the two generations cannot alternate writes after each releases the lock.

### Scale-test finding and bounded-scan requirement

An isolated MariaDB benchmark (5-minute source cadence, 80 archive columns, rows
generated in a test-only database; 64 MiB InnoDB buffer pool) measured:

| Source interval | Rows | Preview | Write cycle | Python peak RSS | MariaDB bytes sent delta |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 month | 8,640 | 1.078 s | 1.480 s | 85.2 MiB | 1.82 MB |
| 6 months | 52,416 | 6.669 s | 7.470 s | 369.1 MiB | 10.75 MB |
| 1 year | 105,120 | 13.952 s | 15.745 s | 708.8 MiB | 21.50 MB |

The MariaDB CPU deltas were 0.23, 0.82, and 1.89 seconds; the
`Handler_read_rnd_next` deltas were 17,757, 105,309, and 210,717; buffer-pool
physical reads were zero at all three sizes. Process-wide RSS peaks were
87,256, 377,968, and 725,848 KiB respectively. MariaDB bytes received per
cycle were 355,131 at each size; bytes sent were 1,816,299, 10,746,607, and
21,498,335 respectively. Four temporary disk tables were created at each
size. These global status deltas include both preview and write cycle.
The benchmark ran on an isolated local server, so timings are comparative,
not production capacity guarantees. The proposed unit's `MemoryMax=512M` is
below the measured one-year working set. **Do not activate this full-scan
implementation under that limit.**

Before operational activation, replace the single unbounded materialization
with two bounded lanes: (1) a short rolling tail for immediate new inserts,
and (2) a persistent full-reconcile scan cursor over fixed, non-overlapping
`dateTime` windows. Each window must atomically persist conflict ledger
read-back, insert audit, target verification, cycle evidence, and the scan
cursor before advancing. Keep every conflict indefinitely. After reaching the
captured high-water timestamp, start a new full sweep from the protected
fence. A late source row inserted into a previously visited window is found
on the next sweep; the tail lane is an optimization and is never the sole
discovery path. The sweep cursor must not be conflated with the insert cursor.
Add restart, late-arrival, crash-at-window-boundary, and no-missed-conflict
tests before raising this PR's status from reviewable prototype to deployable.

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

1. Confirm target schema is `loucka_reconstruction`, all three v2 tables are
   absent or exactly match the proposed definitions, and each is InnoDB. Also
   verify PR #106's canonical v1 cursor/audit/verification tables exist and
   use InnoDB.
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

Read-only unit check on `zl-dev-frontendPocasi` during this review found
`loucka-archive-sync.timer` enabled and active, while its oneshot service is
currently failed closed with a conflict result. Do not enable v2 until the
timer is explicitly stopped/disabled/masked, the old service is inactive, no
v1 writer process remains, and the shared DB named lock is free. This review
did not alter those live unit states.

1. Obtain specific approval for the migration file, dedicated v2 account,
   versioned DEV deployment, and a maintenance window. This PR alone does not
   authorize DDL, permission changes, service changes, or live sync.
2. Preserve the existing v1 unit, timer, cursor, and binaries. Use the existing
   MariaDB backup process; do not create a second backup mechanism. Record its
   restore point and the current unit state.
   Before installing/starting v2, run `systemctl stop loucka-archive-sync.timer
   loucka-archive-sync.service`, then `systemctl disable loucka-archive-sync.timer`
   and `systemctl mask loucka-archive-sync.service`. Confirm `systemctl is-active`
   reports inactive for both and `pgrep -af 'archive_sync_cli.py.*run-once|archive_sync_writer'`
   finds no old writer. On a read-only DB session verify
   `SELECT IS_FREE_LOCK('loucka_archive_insert_sync')=1`; if not free, stop and
   identify the session with `SHOW FULL PROCESSLIST`. Enable v2 only after this
   check; the proposed `Conflicts=` is a second guard, not a substitute for
   stopping the v1 timer.
3. DBA applies v2 DDL/grants in DEV and verifies every table engine, cursor
   fence, and exact `SHOW GRANTS` output. The API account receives no new rights.
4. Deploy this source in a versioned release while v1 remains intact. Run
   `python scripts/archive_sync_split_cli.py preview` against DEV and inspect
   counts/hashes. Initial
   v2 scan adds the extant historical conflicts to the ledger as
   `UNAPPROVED`/`OPEN`; it does not approve or rewrite them.
5. Enable the v2 timer in DEV only after approval. v2 inserts source-only rows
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
11.8 service. Cases include NULL-vs-non-NULL conflict with safe insert,
duplicate source timestamp, concurrent v2 runners, v1/v2 advisory-lock
exclusion, restart and replay, ledger payload and checksum corruption,
pre-commit rollback, connection loss, repeatable-read source snapshot, and a
restricted non-admin cycle denied archive DELETE and approval UPDATE. Opt-in
scale test: `METEO_AUDIT_PERF_TEST=1 METEO_AUDIT_MARIADB_TEST=1
scripts/test_archive_sync_split_mariadb.sh`.

The separate PR does not alter Meteo_audit PR #106, any production web/API
configuration, WeeWX, source archive values, or any meteorological approval
state.
