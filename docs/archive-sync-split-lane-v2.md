# Archive synchronizer v2: split lanes, bounded memory, and DEV cutover

Status: implementation in Meteo_audit PR #107, open for final review. No live
DDL, grants, services, source data, target archive rows, WeeWX, or approvals
were changed while preparing this PR.

## What was carried forward from PR #108

PR #107 remains the single implementation. It keeps v1-compatible shared
`archive_sync_audit` and `archive_sync_verification` tables. The following
security properties from #108 are integrated without adopting its parallel v2
evidence schema:

- `sql/migrations/proposed_archive_sync_split_v2_guard.sql` creates the locked
  `SQL SECURITY DEFINER` insert routine and rejects timestamps at/before the
  protected historical boundary. Runtime v2 has `EXECUTE`, never direct
  `INSERT` on `archive`.
- Runtime ledger grants permit only evidence-column inserts and updates to
  `last_seen_utc`, `last_seen_cycle_id`, and `observations`. Approval and
  resolution fields have defaults `UNAPPROVED`/`OPEN` and cannot be inserted
  or changed by the application account.
- Isolated MariaDB integration tests run the synchronizer as a restricted
  account and verify direct archive insert/update/delete, source writes,
  approval writes, grant-option, and protected-boundary operations are denied.

PR #108 is redundant once this PR is reviewed: its security routine and
privilege restrictions are represented here; its separate v2 audit schema is
intentionally not carried forward because it breaks existing reconcilers.

## Runtime architecture

Two lanes share `loucka_archive_insert_sync`, the advisory lock used by v1.
They have independent durable cursors and run records:

- **FAST**: every five minutes, source high-water timestamp minus a rolling 24
  hours through the captured high-water timestamp. Inserts at most 100 rows per
  transaction. If more are missing, it persists the pending window and resumes
  it; already inserted rows become exact no-ops. It writes all conflicts into
  the permanent ledger during the same transaction.
- **HISTORY**: default seven-day windows, separately configurable from one to
  seven days. A pass stores its UUID and captured upper boundary. It advances
  only after the complete window, conflict read-back, insert audit, target
  verification and cycle record commit together. A partial insert batch leaves
  the window open. On reaching the captured upper boundary it records the
  completed pass and the next invocation starts a new pass from the protected
  fence, catching late rows and changes to already-checked windows.

The source snapshot and target view use InnoDB repeatable-read snapshots. A
protected definer procedure copies the source row for a requested timestamp;
the caller compares all 80 values with its captured source snapshot before
commit. A race, ledger corruption, hash mismatch, missing verification, cursor
mismatch, or lost connection rolls back all transactional state. A lost commit
acknowledgement is safe: retry validates the committed cycle and sees the row
as already present. Existing rows are never updated or deleted. Conflicts do
not block unrelated safe inserts; failures to persist/verify evidence do.

Fast cycles examine at most 24 hours. Historical work, preview and reconciliation
materialize only one bounded window. `MAX_WINDOW_ROWS=10000` fails closed before
row materialization if data density is anomalous. Monitoring uses SQL
aggregates only. The historic reconciler walks one window at a time and retains
only counts and the first 20 errors.

## Reconciliation compatibility

V2 writes new-row audit and verification records to the canonical shared
`archive_sync_audit` and `archive_sync_verification` tables, with
`gw3000-continuous-v2-` batch IDs. Existing v1 history is unchanged. The weekly
unverified-batch join pattern `gw3000-continuous-%` includes v2. The
read-only `archive_sync_split_reconcile.py` validates row JSON and SHA-256,
target postimages, batch row counts, source/postimage hashes, duplicate audit
timestamps, and that detected source/target conflicts have exact ledger
payloads. It supports weekly windows and full bounded passes.

## Isolated performance measurements

Measured on the local isolated MariaDB harness (5-minute synthetic rows,
InnoDB, 7-day windows; figures are test evidence, not production capacity
promises). Each cycle examines at most 2,016 rows. RSS is the synchronizer
process high-water mark (cumulative across the benchmark sequence, which is a
conservative process bound). Network byte counters are MariaDB global status
deltas over each complete pass. No row-lock waits were observed.

| Synthetic span | Source rows | Windows/cycles | Full pass | MariaDB CPU | Bytes sent | Peak sync RSS |
|---|---:|---:|---:|---:|---:|---:|
| 1 month | 8,640 | 5 | 3.024 s | 0.33 s | 2,173,758 | 46.5 MiB |
| 6 months | 52,416 | 26 | 16.582 s | 1.74 s | 13,092,053 | 48.9 MiB |
| 1 year | 105,120 | 53 | 33.230 s | 3.34 s | 26,322,121 | 50.1 MiB |
| 5 years | 525,888 | 261 | 173.389 s | 17.86 s | 131,573,156 | 50.1 MiB |

The five-year pass received 10,815,663 bytes, performed 3,373 buffer-pool/data
reads and 2,158 data writes, and observed zero row-lock waits. The corresponding
read-only reconciliation took 2.154 s (month), 15.297 s (six months), 30.237 s
(one year), and 151.372 s (five years), covering 5/26/53/261 bounded windows
with zero unledgered conflicts. Reconciliation retained the same bounded Python
RSS high-water range and does not fetch the complete archive into memory. A
separate 100%-conflict seven-day sync recorded all 2,016 conflicts in 5.889
seconds at 64.1 MiB peak sync RSS; its companion read-only reconciliation
validated all 2,016 ledger images with zero unledgered conflicts. All observed sync peaks are below the 128 MiB target
and leave margin under the proposed 512 MiB systemd `MemoryMax`. The maximum
transaction in that conflict stress test had 2,016 ledger observations; the
100-row limit applies to new archive inserts, not conflict evidence.

## Regression test evidence

The previously run opt-in performance suite passed before this targeted
read-only reconciliation/grant correction; these changes do not alter the
synchronizer's performance path, so scale benchmarks were not repeated. The
current ordinary isolated run passes 24 functional tests and skips only the
opt-in benchmark. Coverage includes a
2,016-conflict bounded reconciliation stress case, NULL
conflicts plus safe inserts, delayed historical rows outside the fast window,
150 missing rows over resumable batches/restart, concurrent lanes, v1/v2
writer-lock exclusion, source/target snapshot isolation, lost commit
acknowledgement, interrupted transaction rollback, repeated runs, cursor
corruption, corrupted ledger JSON/hash, UNAPPROVED preservation, restricted
runtime account denials, canonical weekly/full reconcile evidence and target
postimage checks. A targeted weekly reconcile test uses separate source-only
and target-only DB users. Reconcile reports backlog, evidence integrity and
unresolved conflicts independently; target rows without audit/conflict
evidence fail integrity, while a correctly ledgered open conflict can coexist
with `integrity_status: PASS` and is reported as `conflict_status: OPEN`.

CI for the final commit must be green before merge. The local isolated harness
tests MariaDB DDL/routine/grants and is not a live database migration.

## Monitoring

`scripts/archive_sync_split_monitor.py` is read-only and reports source-only
backlog, fast cursor age and pending window, current history pass/window and
completion percentage, last complete pass, open conflict count/age, last
successful insert, cycle duration and maximum RSS, failure count/reason, and
reconcile evidence timestamps/status. The systemd services maintain a small
health JSON under `/var/lib/loucka-archive-sync`; no metric relies on loading
archive rows into Python.

Run `python scripts/archive_sync_split_cli.py preview --lane FAST` or
`--lane HISTORY --window-days 7` for a one-window read-only preview. Run
`scripts/archive_sync_split_reconcile.py --mode weekly` or `--mode full` with
the separately provisioned read-only DB connections. These do not write data.

## DBA migration plan

The unified stage order is documented in
[`archive-sync-dba-unified-pr106-pr107.md`](archive-sync-dba-unified-pr106-pr107.md).
PR #106 installs the shared canonical cursor/audit/verification and grants once.
PR #107 then adds exactly five v2 InnoDB tables: FAST cursor, HISTORY cursor,
conflict ledger, cycle evidence and immutable cycle-conflict links. It installs the protected routine and a distinct
`loucka_archive_v2_writer` at the DBA-approved exact host. The runtime receives:

- `SELECT` on source and target `archive`;
- `EXECUTE` on `gw3000_insert_split_v2` (no direct archive `INSERT`);
- `SELECT` and column-limited `UPDATE` for both v2 cursors;
- `SELECT`, restricted evidence `INSERT`, and last-seen-only `UPDATE` on the
  conflict ledger;
- `SELECT,INSERT` on shared audit/verification, v2 cycle and immutable
  cycle-conflict link tables.

No application account gets `GRANT OPTION`, DDL, archive update/delete, or
ledger approval/resolution writes. Secrets are provisioned outside the
migration files. DBA must validate exact grants, object engines, capacity,
procedure definer, and rollback before any DEV application.

Rollback stops both v2 timers/services, retains audit/ledger/cycle records,
revokes only the new v2 identity, and drops only the five v2 tables/routine and
new locked definer after evidence preservation review. It never deletes archive
rows or touches v1 evidence/cursor. Rollback is limited to the specific
transactional changes, audit evidence, grants and service configuration; DB/PBS
backup or restore is outside scope.

## DEV cutover runbook (not executed)

1. Obtain a separately approved DEV maintenance window, DBA DDL/grants, release
   commit and service switch. This PR does not authorize those operations.
2. Record v1 service/timer state and current v1 cursor/evidence counts and
   hashes. Stop and
   disable the v1 timer/service; mask the v1 service. Confirm no v1 process
   remains and `IS_FREE_LOCK('loucka_archive_insert_sync')=1`. Investigate any
   active DB session before continuing.
3. Apply PR #106 shared objects once, then PR #107's five v2 objects and guard
   routine. Apply PR #106 Stage 3 grants exactly once after these objects
   exist. Run schema/engine/`SHOW GRANTS` attestations, verify no application
   `GRANT OPTION` or direct archive `INSERT` for either runtime writer, and
   compare preexisting v1 evidence counts/hashes.
4. Deploy the reviewed code to DEV while both v2 timers remain disabled. Run
   FAST and HISTORY previews; retain counts and hashes. Start only one manual
   cycle of each lane under the restricted runtime identity. Confirm inserted
   rows, evidence, cursors and ledger all commit together and reconciliation
   passes.
5. Enable FAST (five minutes) and HISTORY (15 minutes) timers in DEV. Monitor
   backlog, cursor ages, pass completion, conflicts, RSS, failures and weekly
   reconciliation. Confirm the v1 cursor and all prior archive values are
   unchanged.
6. Rollback: stop/disable both v2 timers and services, verify no process or
   advisory lock remains, preserve v2 evidence, restore the prior DEV release
   and units, and do not restart v1 until its fail-closed conflict is reviewed.

Production deployment, WeeWX changes, approval of reconstructions and source
measurement edits are outside this PR and remain prohibited.
