# Continuous archive synchronization design

Updated UTC: 2026-11-14T18:19:00.764415+00:00. Status: local planning implementation and offline tests are complete; no live writer or deployment exists.

## Authority and present state

The owner-attested current GW3000 serving/source archive is `pocasi-loucka.eu.archive`; `loucka_reconstruction.archive` is the unified historical serving target. Current live snapshot: source watermark 2026-11-14 18:10Z; target watermark 2026-10-29 15:10Z. There are 4,641 source rows after the target watermark, from 15:15Z on Oct 29 through 18:10Z Nov 14, and all 4,641 timestamps are absent from the target. All 61 exact timestamps around the target watermark compare equal for temperature, RH, rain/rainRate, wind speed/gust/direction, barometer, unit code and interval. New-tail source rows are `usUnits=16`, `interval=5`; 183 rows have NULL wind speed/gust, radiation, UV and windrun, 190 have NULL wind direction. NULLs are preserved as NULL. Detailed machine snapshots are in `ARCHIVE_SOURCE_WATERMARKS.json` and `ARCHIVE_SYNC_BACKFILL_PLAN.json`.

## Data flow

1. Read an explicit source and target watermark in UTC seconds, source table schema, source complete-read status, and exact field allowlist.
2. Fetch from `max(0, watermark - lookback)` through a captured source high watermark (upper bound exclusive). Keep a rolling overlap to find late arrivals; periodically reconcile a wider bounded period.
3. Require exact `usUnits=16` and compatible interval for the current target epoch. Do not infer conversions. Any unit/interval change is a conflict requiring a separately reviewed transform.
4. For an absent timestamp, propose one row insert preserving every source NULL. For an existing timestamp, only propose fills where the target field is NULL, the source field is non-NULL, and there is no protected reconstruction event for `(timestamp, field)`. Preserve any target non-NULL value, even if it conflicts; emit a conflict.
5. Detect duplicate source timestamps, target duplicates, unknown source columns, and partial/incomplete reads. Any conflict halts that row/batch and prevents watermark advancement.
6. Write immutable per-batch source/target checksums and before/after snapshots, audit provenance, and an idempotency key. Commit field changes and the new cursor in one transaction. Serialize writers with a DB advisory lock or single-writer lease.
7. Advance the watermark only after a successful complete read and verified commit. Restart from the last committed cursor plus overlap; replays are no-ops. Late arrivals inside overlap are reconciled. Older corrections require a separately authorized bounded backfill.

The local planner is `src/meteo_audit/archive_sync.py`. It produces `INSERT_ROW` and `FILL_NULL_FIELDS` actions only, requires an explicit field allowlist, and rejects source outage, unknown fields, unit mismatch, metadata conflict, duplicate source rows and conflicting non-NULL target values. It has no database connection and performs no writes. Its tests are `tests/test_archive_sync.py` (12 pass).

## Writer requirement

The present Weather MCP correction endpoint cannot import complete archive rows or atomically coordinate a source cursor with a complete-row transaction. Do not emulate a sync by issuing thousands of correction calls or bypass the MCP with unreviewed SQL. The minimum production extension is a dedicated sync service/DB role limited to `SELECT` on the confirmed GW3000 source table and a stored procedure (or narrowly scoped writer endpoint) on `loucka_reconstruction` that can: insert absent archive rows, fill NULL fields only under an audited field-level policy, read protected reconstruction keys, write an immutable sync audit record, and atomically advance a sync cursor. It must have no UPDATE permission on non-NULL meteorological values, no DELETE, no DDL, and no access to other databases. Exact grant and procedure design require DBA review and separate owner approval.

## Limits and separation

- Historical backfill (the current 4,641 rows) is separate from future incremental synchronization and needs a separate approval package.
- Historical E4 rain semantics do not automatically invalidate current GW3000 rain readings, but no current tail rows were applied; sensor/source calibration and target-field overlap still require the approved writer's preflight.
- Existing read-only MCP dry-runs do not prove source content or transaction semantics.
- No service, scheduler, production API, or frontend was changed.
