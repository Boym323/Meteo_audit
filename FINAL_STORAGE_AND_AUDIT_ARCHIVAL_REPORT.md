# Final storage and audit archival report

**Audit date:** 2026-11-29 (Europe/Prague). **Target:** `zl-dev-frontendPocasi`, LXC 117. This work preserved the production WeeWX source archive and all original measurements. No weather calculations, reconstruction runs, imports, grants, schemas or weather values were changed.

> **Závazné rozhodnutí vlastníka (2026-11-23):** DB/PBS backup, jejich
> kontrola a restore testy jsou mimo rozsah a přijatým rizikem vlastníka;
> nejsou blokátorem projektu. Nevytvářet zálohy ani novou MariaDB/LXC.
> Historické údaje o zálohách níže nejsou aktuální provozní požadavek.
> Rollback konkrétní změny zůstává povinný a je řešen transakční/auditní
> evidencí změny, nikoli DB obnovou. Archivace auditních podkladů je oddělená.
> Automatický GitHub workflow pro restore drill byl vypnut; běžné syntetické
> sync/import testy CI zůstávají povolené.

## State before and after

| Measure | Before | After | Result |
|---|---:|---:|---|
| Root filesystem | User-provided initial estimate: 14 GiB, 74%, about 3.8 GiB free; the nearest saved rounded sample was 9.7 GiB used / 4.4 GiB free | 9.2 GiB used / 4.9 GiB free, 66% | About 0.5 GiB recovered against the nearest saved sample, or about 1.1 GiB against the initial free-space estimate. Both are rounded; no byte-precise initial counter exists, so exact attributable recovery cannot be claimed |
| Journal | 332.1 MiB | 138.6 MiB | 193.5 MiB vacuumed; 30-day/150-MB limit configured |
| npm cache | 194,516,490 logical bytes | 63 KiB | npm's cache cleaner completed |
| pip cache | 67,776,769 logical bytes | absent | Removed directly; pip was not installed |
| Codex plugin staging tree | 84,097,394 logical / 79,689,728 allocated bytes | 1.5 KiB `.tmp` remains | Temporary mirror removed; active plugins retained |
| Total selected cleanup candidates | ~330 MiB logical caches/staging plus 193.5 MiB archived journal | — | `df -h` now reports about 0.5 GiB net relief; exact physical delta unavailable because a byte-precise pre-cleanup baseline and ZFS host properties were not captured |

`df -h` uses coarse rounding (0.1 GiB); after cleanup early measurements initially appeared unchanged, then later showed 9.2/4.9 GiB, consistent with delayed block accounting/reclamation. This is about 0.5 GiB net by rounded figures, not an exact byte delta because a byte-precise pre-cleanup baseline was not captured. The journal made fresh writes during verification. `lsof +L1` found no open deleted files. The root filesystem is ZFS-backed and its mount advertises `noatime`; `zfs` is unavailable in the unprivileged LXC, so snapshot retention, dataset compression, quota/refquota and host-side pool allocation cannot be measured here. APT cache had only 66 KiB; its prior cleanup was too small to move rounded `df`. NPM/PIP cleanup was confirmed with `du`; `df` reflects ZFS dataset accounting and possibly snapshot-held blocks.

## Inventory and duplicate detection

An internal detailed file-level inventory was generated for 15,048 files across the five audit workspaces and root audit checkout, excluding `.git`, virtualenvs, `node_modules` and bytecode. To avoid publishing private absolute paths, per-file hashes, historical evidence and internal addresses to this public repository, `reports/2026-11-29-audit-file-inventory.csv` contains only 82 aggregate groups by workspace category, extension and upstream-index tracking. The secure detailed inventory remains on the LXC and is not included in Git. No row is a deletion authorization.

Confirmed exact-content duplicates include:

- `/opt/meteo-audit/FINAL_MIGRATION_MANIFEST_20261117.jsonl`: 128,967,733 bytes, SHA-256 `a6ed14c902b9bec4e746c00aeb71aed225b9672363592cf5add3d57a3a242ef6`. The exact duplicate previously at `/root/meteo-audit/` was removed after checksum and dependency checks; the canonical copy remains.
- CHMI 2018 raw series are duplicated in `/opt/meteo-audit/data/chmi-2018/raw/` and `chmi-priority-temperature/raw/` for overlapping months; exact per-file SHA matches were observed.
- Multiple source-gap exports and release evidence are byte duplicates inside `/root/meteo-audit`; these are retained pending archive and project owner policy.

Core preserved artifacts:

| Artifact | Size / allocated | SHA-256 / verification |
|---|---:|---|
| `historical_value_concordance.sqlite` | 1,663,004,672 / 1,359,569,408 bytes | `1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba`; SQLite `quick_check=ok`, 4 tables, DELETE journal mode, 406,007 pages, freelist 0 |
| `loucka_historical_provenance_completion_v1.zip` | 1,239,004,867 / 1,239,847,424 bytes | `6865afc0a4ee9801e67187fa4ddf56ddbbd92e5e5d37ac62ce7cb99d7f6d5ae3`; 30 entries, full integrity pass |
| `loucka_migration_final_handoff_20261117.zip` | 15,667,437 / 15,544,832 bytes | `9b5fc2245087bf0256558c2e5372cc2d5dd0ec050bf500a63a5ba1917a23d44b`; 33 entries, full integrity pass |

There is no mounted NAS/NFS/SMB/SSHFS or other approved persistent archive. All shown audit-artifact paths are on the LXC ZFS root. No unique audit database, package, export or sole source copy was deleted. Database/PBS backup handling is outside scope under the owner decision.

## Runtime and dependencies

- `loucka-weather-api`, private RH preview and private pressure preview are active. Their configuration and read paths were inspected. MariaDB is remote; no local `mariadbd` service is running.
- Timers include GW3000 pull, source monitor, camera collector, alert collector, preview deploy, ADS-B collector, archive sync and read-only reconciliation. No audit artifact cleanup service or cron job exists.
- Camera archive is 523 MiB, with 120 frames and 29 MP4; the 10-minute collector is active. No retention change was made.
- `/srv/loucka-preview/releases` contains 209 commit-addressed release directories, 11,933 files, ~238 MB logical/~157 MB allocated. Current is SHA `67e5a0201b366e1d5bf0024bc8d52bcd80235b7f`. The deployment runbook explicitly forbids automatic deletion and requires a planned manual rollback procedure; no release was removed. Proposed policy: after owner approval, retain current plus at least 10 known-good releases (including the last backend-compatible release), and verify all active symlinks and API code compatibility before pruning.
- Codex current daemon is version `0.172.0`; inactive `0.171.0` consumes about 278 MiB. The supported CLI has `update` but no documented safe prune command, so both binaries, history and databases were preserved.
- No WeeWX service exists in this staging LXC. The public production site remains separate.

## MariaDB audit evidence

Connection used `/root/meteo-loucka-ro.cnf` and every metadata/data query was in `START TRANSACTION READ ONLY`. Visible schemas are `pocasi-loucka.eu`, `loucka_reconstruction` and `weewx_WH1080`; `pocasi-loucka.eu_GW1000`, `pocasi-loucka.eu_old` and `old_weewx` were not visible to this account/instance. No privilege changes were attempted.

`loucka_reconstruction` contains 26 tables. Observed evidence includes:

- `archive` 1,566,062 rows as estimated by `information_schema`; `reconstruction_changes` has 113,154 records by exact `COUNT(*)` (95,312 `applied`, 17,842 `reverted`) with original/new/source values, reason, state and timestamps; `reconstruction_candidates` has 365 exact rows; `reconstruction_batches` has 24 exact rows (20 pending, 4 cancelled).
- Humidity April 2022 table: 3,743 records; rain July 2021 audit/QC/reconstruction and backups remain separate.
- Pressure V3: exact `COUNT(*)` is 1,697,621 in both `pressure_reconstruction` and `pressure_reconstruction_stage_v1`, from timestamp 1,238,345,100 through 1,795,513,500. Status groups preserve `ESTIMATED_UNAPPROVED`, `ESTIMATED_UNAPPROVED_CHMI_REFERENCE`, `ESTIMATED_UNAPPROVED_HOURLY_ERA5`, `PROTECTED_Q1_2018`, `UNRESOLVED` and `UNRESOLVED_SUPERSEDED_VALUE_REJECTED`. Q1 protected marker was present for 18,523 rows. There were 150,942 archive reconstruction `ESTIMATED_UNAPPROVED` values and 1 import-audit row containing release ID, source SHA-256, row count and approval state. No approval was inferred.
- `archive_sync_audit`, cursor and verification tables retain insert-only GW3000 source/postimage audit data. No audit-only data was inserted by this task.
- Final migration summary dated 2026-11-17 records 92,664 operations: 298 already applied and 92,366 quarantined, including estimated, protected, disputed or unresolved semantics. This full decision manifest is not proven to be fully represented in DB. Import requires a new dedicated schema/table proposal, exact source contract, privileges review, validation plan and rollback approval; none was run.
- Statistical readiness is in structured JSON/CSV locally. Reports note unresolved provenance and estimates that prevent publication readiness. No values were approved or published.

No new database schema or migration was needed for the work completed. Original `pocasi-loucka.eu.archive`, WeeWX and live measurements were not changed.

## GitHub/source status

Relevant existing remotes are `Boym323/Loucka_weather` for the web/service and `Boym323/Meteo_audit` for audit code. `/opt/meteo-audit`, `/opt/meteo-audit-issue26`, `/opt/meteo-pressure-chmi`, `/opt/meteo-pressure-whpilot` and `/root/meteo-audit` are separate worktrees/clones pointing at `Meteo_audit`. Their code branches have upstream history, but large local evidence is untracked or modified. The main/root worktrees have many unrelated, sensitive or bulky untracked files and were not pushed. Reviewed source, tests, SQL and method documentation were submitted separately from generated data.

- `Meteo_audit` PR [#101](https://github.com/Boym323/Meteo_audit/pull/101), head `314b47afb1e12b8a8ba02f90ae39b869e0ddcc82`, merged by squash as `87bbe0b706c73b57194813a78e18f5934013899a`; GitHub CI passed.
- `Loucka_weather` PR [#222](https://github.com/Boym323/Loucka_weather/pull/222), head `c457691c7f7abbb1d4822e210f84d207833ed636`, merged by squash as `6d3a714d3efdf419d7e22ff54312f5b6133e3d3d`; documentation-only repo has no CI workflow.
- `Meteo_audit` source PR [#102](https://github.com/Boym323/Meteo_audit/pull/102), head `b9b10010c9648da6f0d476b2054b3ca9d2f01fb8`, merged by squash as `83493ea74fbbb51dc77e2a8ab4e2a530b5b401ed`; GitHub CI passed. It contains 165 source/test/SQL/method files, no generated exports or databases.
- `Meteo_audit` source PR [#100](https://github.com/Boym323/Meteo_audit/pull/100) remains open at `5b5ce0e6a828217583afc081e81f0031558dfb50`; its CI run is still queued and the branch conflicts with `main` (84 commits ahead, 7 behind). It is not merge-ready.
- Both base branches for #101/#222 were unprotected; the exact final diff checks found no literal private IPv4 addresses. Security issue [Loucka_weather #223](https://github.com/Boym323/Loucka_weather/issues/223) contains only redacted findings.

Before GitHub publication, the new report/scripts were checked for credentials, private host addresses and raw logs. `.gitignore` was extended for SQLite WAL/SHM sidecars. The web repo uses a clean worktree for a context note. No database dump, raw export, private address, credential, environment file, Codex history or large dataset is included.

## Actions and validation

Removed only: NPM cache, PIP cache, `/root/.codex/.tmp/plugins` (temporary plugin staging checkout), and archived journals older than the 30-day window. Set `/etc/systemd/journald.conf.d/60-loucka-retention.conf` to `SystemMaxUse=150M` and `MaxRetentionSec=30day`. `systemd-journald` restarted and reports 138.6 MiB current use. Existing Codex sessions/database and both installed Codex binary versions remain.

Read-only validation:

- `deploy/lxc/site-readiness-audit.sh`: PASS with no critical local blocker. It matched local/public deployment at `67e5a02`; local and public health APIs returned 200; archive/live/GW3000/camera/CHMI source freshness was healthy; enabled timers, FFmpeg, MP4, disk/memory and port exposure were checked.
- `deploy/lxc/preview-operations-check.sh`: 0 FAIL, 1 WARN. Sync timer and nftables checks pass, local/repo/public SHA match. Actual post-reboot firewall persistence, remote MariaDB ACL and full backend rollback remain unverified.
- Final local and public `/api/v1/readyz` returned `ready=true`, with API/archive/live/camera all `ok`. Ten relevant weather/ADS-B timers were listed; all four main services (API, RH preview, pressure preview, Nginx) active; `systemctl --failed` empty.
- SQLite quick check passed; both ZIP tests passed; gzip CRC/read test passed; manifest duplicate SHA matched; no open deleted file was found.
- No meteorological tests or recomputation were run, by design.

## Historické restore instrukce — nahrazeno rozhodnutím vlastníka

Starší restore postupy a odkazy na DB/PBS obnovu jsou archivní text, nikoli
aktivní projektová instrukce. **Nespouštět, nekontrolovat zálohy ani neprovádět
restore test.** Vlastník přijal riziko obnovitelnosti mimo rozsah. Pro obnovu
unikátního auditního souboru platí pouze jeho archivní kopie a checksum/readback;
to není DB/PBS restore.

## ZFS host-only read-only checks

Run on the Proxmox host (replace CTID only if independently confirmed; current container is 117):

```sh
zfs get -H -o name,property,value compression,compressratio,quota,refquota,used,available,usedbysnapshots,usedbydataset rpool/data/subvol-117-disk-0
zfs list -t snapshot -o name,creation,used,refer rpool/data/subvol-117-disk-0
pct config 117
```

These are read-only. Do not destroy snapshots or resize the disk without explicit approval. MariaDB/PBS backup inspection is outside this project's scope.

## Remaining blockers and risks

- No approved NAS/persistent archive is mounted. Unique audit sources remain local; their archival is separate from database/PBS backup handling.
- The detailed 15,048-row path/hash inventory is intentionally retained only on the LXC due to private paths and possible internal addresses. The committed CSV is aggregate only; re-run the internal audit under controlled access before any future deletion. No safe-delete candidate was acted on.
- Root-only DB grant visibility is limited to schemas exposed to the configured read-only account. Unlisted schemas and effective grants were not inferred.
- Final migration decisions for 92,366 quarantined items are not fully stored as structured rows in the live DB; database import awaits schema/grant approval.
- Database/PBS backup restoreability is not assessed by owner decision and is not a project blocker.
- Release/camera retention needs owner-approved policy; Codex old binary pruning has no supported safe command identified.
- ZFS snapshots, compression and quotas require host commands above.
- GitHub branches and PR metadata were verified remotely. CI has no runs for these heads, so repository Actions validation remains unavailable. PRs remain open pending normal review/merge.

## Historical snapshot: structured audit import dry-run (2026-11-29)

This subsection records the earlier preflight before the owner decision was
applied to project instructions; later operational status is in the final
section below. Its backup/restore conditions are superseded and must not be
followed.

Documentation PRs #101 and #222 were merged after final diff and repository checks. Source PR #102 was merged after its CI passed. Source PR #100 remains unmerged because its branch conflicts with `main` and its CI run has not completed.

No MariaDB DDL or writes were executed. The available credential is also configured in the active web API environment and has privileges beyond SELECT on `loucka_reconstruction`; it is therefore not an acceptable import identity. No distinct audit-import credential was found. The MariaDB server is remote, and database table size/free-space metadata is not a measure of server filesystem headroom. A remote free-space/capacity check was unavailable. These are concrete blockers to the approved import preconditions, not a rejection of the proposed audit tables.

Local source validation, without meteorological recomputation:

- `FINAL_MIGRATION_MANIFEST_20261117.jsonl`: 92,664 operation records; 92,664 unique operation IDs and natural keys `(dateTime, variable, operation)`. The file SHA-256 is `a6ed14c902b9bec4e746c00aeb71aed225b9672363592cf5add3d57a3a242ef6`. It contains 92,366 `QUARANTINE` decisions and 298 `ALREADY_APPLIED` rows. All 92,664 retain `REQUIRES_SEPARATE_OWNER_APPROVAL`; import must not alter these statuses.
- `historical_value_concordance.sqlite`: SHA-256 `1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba`; read-only SQLite `quick_check` returns `ok`. Its timestamp evidence has 1,695,104 unique timestamp keys, and its field rollup has 1,800 unique `(period, variable)` keys. It remains a source snapshot, not a substitute for a relational audit ledger.
- `STATISTICAL_READINESS_CURRENT.json`: SHA-256 `cd1e069fdf228bd712fd436455735734c3e14bdc31c51033a89193a7f93b908c`; arrays have 51,528 daily, 1,704 monthly, 144 annual, 1,704 provenance, 1,651 missing-data, 1,704 publication-blocker, and 1,651 reconstruction-recommendation rows; each array's natural key is unique. Snapshot time is 2026-11-15T16:03:04Z and it refers to the SQLite snapshot above.

The existing `loucka_reconstruction` tables do not establish content-equivalence for those complete source sets. A direct lookup of manifest `audit_event_id` found only 7 matching references among the 298 `ALREADY_APPLIED` records; that is not sufficient to classify the remaining records as absent or to import them. A natural-key/value/source comparison against every candidate ledger and archive-sync audit table remains a required preflight, and no import was made on the basis of row counts alone.

### Proposed audit schema in existing MariaDB

After the preconditions below pass, create separate audit-only tables in `loucka_reconstruction`, each keyed by a deterministic source fingerprint and natural key. Suggested logical tables:

- `audit_import_source`: source kind, source SHA-256, source URI/path identifier (redacted/relative), row count, schema version, capture time, import time, importer identity, validation summary.
- `audit_migration_operation`: source SHA-256/import ID, unique operation ID, `dateTime`, variable, operation, all original/candidate values, units, source identifiers, reason, event references and unmodified approval/quality states. It stores a canonical row hash and structured metadata.
- `audit_concordance_evidence`: source SHA-256/import ID, evidence kind, natural key, timestamp/period/variable, units, original source and target values, provenance/correction flags, canonical row hash and structured evidence. Snapshot metadata is represented as its own evidence kind.
- `audit_readiness_result`: source SHA-256/import ID, output kind, period/local-day, variable, all original metrics/reasons/flags, canonical row hash and structured metrics.

Use `utf8mb4`, explicit source timestamps and units, deterministic canonicalization documented alongside the importer, unique keys on the stated natural keys, and foreign keys to the import-source record where MariaDB engine/schema rules permit. Never write these rows into `archive` or mark any estimate approved. Preserve `RESTORED`, `ESTIMATED`, `UNAPPROVED`, quarantine and other source values verbatim.

### Required import runbook and rollback

1. Obtain approval for a separate, temporary audit importer account scoped only to the new audit tables; do not reuse the API principal. Record effective grants and verify the API principal remains SELECT-only after its separate security remediation.
2. On the MariaDB host, have the DBA report available tablespace/filesystem capacity and quota, expected index/data expansion, engine, binlog/replication constraints, and maintenance window. LXC free space is not a proxy for this remote capacity.
3. Use the already-passing synthetic MariaDB CI tests for DDL compatibility; no persistent test instance is required. On the existing server, inspect `SHOW CREATE TABLE`, server version, collation and engine before any approved DDL. Estimate sizes from canonical serialized rows and indexes. Dry-run computes source hashes, row hashes, counts, natural-key uniqueness, per-source totals and a collision report without writes.
4. Compare each incoming natural key and canonical content hash against *all* equivalent existing ledgers. Exact matches are skipped and accounted for; any same-key/different-content collision aborts the whole source. Do not infer missing data from a count mismatch alone.
5. Import one source fingerprint per transaction/bounded batch into only the new audit tables. Enforce unique keys; validate inserted + exact-skipped = source count and compare deterministic aggregate hashes and representative full rows from source to DB. Record validation outcome in the import-source record only after the transaction validates.
6. Rollback by deleting only rows tagged with that import ID/source fingerprint, after checking no references were added and no approval state changed. Keep the import manifest/tombstone and pre-import schema definitions. Because MariaDB DDL may auto-commit, schema rollback is a separately reviewed `DROP TABLE` of only the newly created, empty or precisely attributable audit tables; never roll back unrelated reconstruction or production tables.

Until separate credentials, server-capacity evidence and full content-equivalence dry-run exist, the source SQLite, JSON and manifest remain the authoritative local audit artifacts and must not be removed.

## Web API least-privilege design and security follow-up

The API and the audit tooling currently share the available MariaDB identity. Effective grants include write/schema-management authority in the reconstruction schema. No grants were changed. This is tracked in [Loucka_weather issue #69](https://github.com/Boym323/Loucka_weather/issues/69) and a separate redacted security issue [#223](https://github.com/Boym323/Loucka_weather/issues/223). Public code also has hard-coded internal endpoint/identifier references; exact values and locations are withheld from this public report/issue pending remediation.

For issue #69, the proposed replacement is a dedicated principal, e.g. `'loucka_api_ro'@'<approved-api-source-host>'`, scoped to SELECT on `pocasi-loucka.eu.archive` and the 45 currently existing daily summary tables the API can address. The table list was derived from `api/src/metrics.ts`, `api/src/db.ts` and read-only `information_schema.TABLES` inspection. `windSpeed` maps to `archive_day_wind`; wind-direction and gust-direction queries also read their dedicated tables and gust direction joins `archive`. Do not grant schema-wide access, DML, DDL, `GRANT OPTION`, or access to `loucka_reconstruction`. `information_schema.COLUMNS` is used for metadata discovery and needs no explicit application-table grant. Confirm the API's source host from deployment configuration through the DBA's private channel; do not put an internal address in the public PR or issue.

Administrator SQL template (placeholders intentionally require private operator substitution; no password is embedded):

```sql
CREATE USER 'loucka_api_ro'@'<approved-api-source-host>' IDENTIFIED BY '<secret-from-approved-secret-manager>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_ET` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_ET24` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_UV` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_altimeter` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_appTemp` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_barometer` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_cloudbase` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_dayET` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_dewpoint` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraHumid1` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraHumid2` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraTemp1` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_extraTemp2` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_heatindex` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_humidex` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inDewpoint` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inHumidity` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_inTemp` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_distance` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_disturber_count` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_noise_count` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_lightning_strike_count` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_luminosity` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_maxSolarRad` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outEquiTemp` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outHumidity` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_outTemp` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_pm25_1` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_pressure` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_radiation` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_rain` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_rainRate` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp1` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp2` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp3` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp4` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp5` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_soilTemp6` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_wbgt` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_wind` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windDir` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windGust` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windGustDir` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windchill` TO 'loucka_api_ro'@'<approved-api-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive_day_windrun` TO 'loucka_api_ro'@'<approved-api-source-host>';
SHOW GRANTS FOR 'loucka_api_ro'@'<approved-api-source-host>';
```

Configuration cutover: create the secret in the approved secret manager; prepare an API config change in a reviewed PR; validate connectivity and exact query coverage in staging; retain the existing API config for rollback; switch only the API service to the new principal, restart that service in an approved deployment, check `/api/v1/readyz` and all API routes, and confirm grants using a DBA read-only session. Rollback restores the prior API credential/config and restarts the API. Do not revoke or alter the shared principal as part of this task; it may be in use by audit tools. DBA grant creation and any production configuration cutover remain operator-controlled.

## Repository and PR follow-up

A separate redacted security issue was created as Loucka_weather #223 and issue #69 was updated. PRs #101 and #222 were merged with squash commits shown above. Source PR #102 preserved 165 reviewed Python/SQL/test/method files without generated datasets; its local CI-equivalent run had 351 tests pass, 22 evidence-dependent skips, zero failures/errors, and GitHub CI passed. The source commit in PR #100 (`5b5ce0e6a828217583afc081e81f0031558dfb50`) preserves the DST-aware interval implementation and secret scanner, with 15 focused tests passing; that branch remains blocked by conflicts and queued CI. Nine files with internal endpoint references or possible credential patterns and three direct application scripts were excluded from public commits. Large generated outputs and raw data were not bulk-added.


## Final post-merge verification (2026-11-29)

- `deploy/lxc/site-readiness-audit.sh`: completed with no critical local blocker. Local/public API readiness returned ready; `/api/v1/live/current` and `/api/v1/monitor/status` returned HTTP 200. Camera archive, source freshness and deployed SHA checks passed after the documentation merge synced.
- `deploy/lxc/preview-operations-check.sh`: second read-only run reported 0 FAIL and 1 WARN. The warning remains actual reboot firewall persistence and external port isolation; MariaDB ACL and full backend rollback also remain outside this LXC verification. An earlier invocation coincided with the five-minute archive sync timer transition and transiently reported two timer failures; read-only `systemctl status` showed it active/waiting, and the subsequent audit passed.
- `systemctl --failed`: 0 failed units. The archive sync timer is active/waiting; its most recent run exited successfully. Weather API, previews, Nginx and the camera collector were active at validation.
- Final root `df -h`: 14 GiB size, 9.2 GiB used, 4.9 GiB available, 66%. Byte counters at final sample: 15,032,385,536 total, 9,827,516,416 used, 5,204,869,120 available. Journal use was 139 MiB. No audited database or data artifact was deleted.
- SQLite quick check and ZIP/gzip integrity checks remain passed from the initial finalization run. No approved NAS/archive target became available; important artifacts remain local and must not be removed.


The table-scoped API grant list above was validated read-only against the current schema: all 45 expected daily-summary tables exist. This inventory is point-in-time; repeat the allowlist/schema comparison before future API metric changes. No grant or API configuration was changed.


### Clarification on cleanup accounting and preview sync

The initial cache cleanups changed `df -h` little or not immediately because the output is rounded to 0.1 GiB and the removed cache allocations were relatively small; a later sample showed the rounded 0.5 GiB difference against the nearest saved measurement. No open deleted files were found. Compression ratio, quota/refquota, snapshot-retained blocks and dataset-level free space were not visible from the container and remain unverified; the exact read-only Proxmox-host commands are listed above. No snapshot or backup was removed.

After Loucka_weather PR #222 (documentation-only) merged, the enabled `loucka-preview-sync.timer` advanced `/srv/loucka-preview` to the new main SHA. The inspected `auto-deploy-preview.sh` explicitly targets the test-only preview release directory; the PR changed documentation only, and no production application code/configuration or meteorological data was deployed or changed. Health/readiness checks passed on the preview after sync. No manual deployment was run.

## Continued close-out — 2026-11-29

### Database account boundary and exact blocker

A read-only account/consumer inspection confirmed that the credential configured for `loucka_web_ro` is loaded by `loucka-weather-api.service`, `loucka-rh-preview.service`, `loucka-archive-sync.service`, `loucka-archive-reconcile.service`, and `loucka-archive-full-reconcile.service`. `loucka-pressure-preview.service` does not load that database configuration. The API account's effective grants include `GRANT OPTION` and DDL/DML on `loucka_reconstruction`, so it does not meet the requested SELECT-only API policy. No usable DBA credential was available in the LXC. No grant or service configuration was changed.

The monolithic DBA proposal `sql/admin/2026-11-29-audit-account-remediation.sql` is historical and superseded by the staged SQL in `sql/admin/2026-11-29-staged/`. Do not run the monolithic proposal. The active plan targets the existing `loucka_reconstruction` schema and current MariaDB infrastructure; no persistent test server, clone, new database instance, or LXC is required. The shared API environment must be split by service-specific credentials; each service config change remains subject to its own approved cutover and rollback.

No audit data import was run. Preconditions still missing are DBA-created dedicated principals, explicit approval of the exact DDL/grant diff, and existing-server capacity evidence. Synthetic DDL/integration validation is already covered in CI; no isolated persistent DB is required. The existing import dry-run's natural-key and content checks remain the reference; no row-count-only import was attempted, no meteorological value or approval state changed.

### Service state observed

The archive-sync timer remains enabled. Its 2026-11-29 run failed closed with `continuous snapshot contains conflicts; no rows written`, because target rows differed from source. No rows were written by that invocation. This conflict is not bypassed. The other preview/API services were active during inspection; the exact read-only readiness scripts are rerun separately in this close-out. No production service was restarted or deployed.

### NAS transfer manifest

No approved NAS mount, mount credentials, or NAS destination was available. The existing targeted transfer manifest (not a rerun of the 15,048-path inventory) is at `/root/meteo-audit/NAS_ARCHIVE_MANIFEST_2026-11-29.csv`. Per the owner decision, exclude its one path under `final-database-backups/` from all audit artifact handling; it was not inspected or verified. The remaining 326 unique audit artifacts total 3,767,324,795 logical bytes and 2,930,281,472 allocated bytes according to the manifest metadata. It includes pressure-reanalysis v2/v3 and named migration/provenance/readiness artifacts. The CSV has per-file path, size, mtime and SHA-256; these audit-artifact checksums are not database backup checks. The exact duplicate root copy of the 2026-11-17 JSONL manifest was deleted after verifying identical SHA-256 and no runtime or script dependency; the `/opt` canonical copy remains in the audit artifact set.

Exact NAS destination information still needed: approved Synology server/share, SMB or NFS protocol, approved service identity/secret delivery, and write/readback permission. Once supplied, mount a dedicated path (for example `/mnt/audit-archive`) using a root-only credentials file from the approved secret manager (SMB credentials file mode 0600; never pass a password on the command line), copy with metadata preservation, verify every CSV SHA-256 on the mounted destination, run ZIP `unzip -t`, gzip full-stream validation, and SQLite read-only `PRAGMA quick_check`; then perform a read-back restore test. Only after this succeeds and service/path references are checked may redundant local copies be removed. The NAS manifest remains local because its full paths are private operational metadata.

### PR #100 and reproducible source

PR #100 was reviewed against current `main`: its DST-aware implementation, secret scanner, CHMI downloader and tests are already present byte-for-byte through earlier merged changes. Its additional generated database receipts/manifests and compressed operation-level output are not appropriate public repository content. Two reusable migration evidence tools were unique to #100; the capture script embedded an internal database hostname, which has been removed from the candidate version and its emitted source identity. A separate clean PR contains those two tools, the package instructions and the DBA SQL proposal; it does not contain database dumps, raw operation-level exports, credentials or internal addresses. Local checks passed for Python compilation, repository secret scanning and independent validation of the already-generated operation package (`PASS`, 92,724 operations, zero validation errors). The live capture/recalculation was not rerun. PR #100 is to be closed as superseded only after the clean replacement PR is visible and its CI result is available.

### Remaining verification and safety boundaries

The account remediation cannot be attested until a DBA provisions the isolated identities and confirms effective grants. The targeted public API and operational audits can still establish current service health but cannot substitute for MariaDB ACL attestation, host firewall persistence after reboot, MariaDB network isolation, or live rollback tests. Reboot/firewall and frontend/backend rollback tests require an agreed maintenance window; no outage-causing operation was performed. No NAS transfer, MariaDB DDL/import, firewall change, service credential cutover, or production deployment occurred. The only deletion was the verified duplicate manifest copy described below.

Additional validation for this continuation: `test_time_bounds.py` passed 15 tests and `test_chmi_2018_download.py` passed 7 tests using the existing LXC virtualenv; the capture/validator tools passed `py_compile`; the current generated manifest validator passed 92,724 operations with zero errors. The CHMI test used temporary test fixtures and made no DB writes.

Final read-only scripts rerun on 2026-11-29: `deploy/lxc/site-readiness-audit.sh` completed with no critical local blocker; local and public readiness were true and `/api/v1/live/current` plus `/api/v1/monitor/status` returned HTTP 200. Camera archive, source freshness and local/public deployed SHA checks passed. `deploy/lxc/preview-operations-check.sh` completed with `0 FAIL; 1 WARN`; timers, local/public SHA, preview readiness and current nftables syntax/runtime checks passed. The warning remains actual post-reboot firewall persistence and NPM-versus-untrusted port isolation. Neither script attests MariaDB grants, verifies a reboot, tests a live backend rollback, or changed any state. Current root filesystem remains 14 GiB, 9.2 GiB used, 4.9 GiB available (66%).

Post-check status: `systemctl --failed` currently lists only `loucka-archive-sync.service`, corresponding to the fail-closed source/target conflict described above; its timer and other checked API/preview/camera/ADS-B timers are active. The failure was not reset because that would hide unresolved reconciliation evidence. Latest byte-level disk sample is 15,032,385,536 total, 9,834,070,016 used and 5,198,315,520 available (66%). The internal NAS CSV SHA-256 is `e17f5010b294c3c12c5d264dc92306854a7d32e4b887218975f85785fa18a23c` (328 lines including header).

PR status after review: PR #106 is open. Its source additions and final report through commit `f33d2c4bf2e7f33a0247e3413583c034761b1939` passed GitHub CI run `46260319590`. Repository `AGENTS.md` requires the normal human PR workflow and says not to auto-merge, so it remains open for review. PR #100 is still open, has a merge conflict and queued CI. Its already-merged code/test changes match `main`; its two unique reusable scripts are now in PR #106. Its raw generated outputs are intentionally excluded from public GitHub and remain in the local archive set. PR #100 will be closed as superseded after the replacement source PR is merged, so its unique source content is on `main` first.

## Targeted follow-up — archive sync, staged ACLs, and import tooling (2026-11-29)

This section supersedes earlier snapshot counts above where the same facts have advanced. It records the latest read-only state at 12:32 UTC.

### Archive sync and reconciliation

- First retained conflict failure: `2026-11-29 11:32:10.972Z`; last successful sync `11:27:08Z`. There have been 13 fail-closed attempts through `12:32:12Z`.
- Latest health: status `CONFLICT`; source max `12:30Z`; target/cursor `11:25Z`; lag 3,900 seconds; 166 conflict timestamps; 13 new source-only timestamps (`11:30Z`–`12:30Z`) are blocked. Every attempted snapshot reports `no rows written`; cursor has not advanced. The backlog is still increasing with each five-minute observation.
- The 166 active-window records differ in exactly eight fields (`UV`, `luminosity`, `radiation`, `windDir`, `windGust`, `windGustDir`, `windSpeed`, `windrun`): source non-NULL, target NULL. This is 1,328 field differences. Their target rows match stored audit payloads and verified postimage hashes; each has audit and verification evidence. None overlaps `reconstruction_changes`. That demonstrates no recorded target-side reconstruction for those timestamps, but does not establish authorization for source-side fills; the source writer/binlog audit is still required.
- `archive_sync_audit`: 8,880 rows; `archive_sync_verification`: 2,629 rows through the last verified batches; continuous cursor remains `11:25Z`. The weekly reconcile and full reconcile each report 224 older mismatching timestamps (`2026-11-27 06:45Z`–`2026-11-28 08:05Z`) with all row-availability, audit-presence, audit-hash, verification, and target-postimage checks otherwise clean. Weekly and full reconcile completed read-only with `REVIEW_REQUIRED` (exit code 2). Three sync/reconcile oneshot units now retain failure state; their timers remain scheduled. Failure states were not reset.
- A separate conflict ledger and independent source-only insertion cursor could prevent historical conflicts from blocking all new inserts, but would change the reviewed runner's fail-closed contract. No bypass or runner change was made. A future two-stream design is documented in [the conflict response](docs/archive-sync-conflict-response-2026-11-29.md); it needs isolated tests and owner review before any activation.

### Database roles and structured import

Consumer review confirms: web API needs SELECT on `archive` and 45 current daily summaries; RH preview needs SELECT on `archive`; pressure preview is file-backed and has no MariaDB consumer. Archive sync requires source SELECT and a separate target writer for INSERT-only reconstruction archive plus cursor/audit/verification operations; reconcile can use a different read-only identity; importer needs only isolated audit-table access. No app account should receive `GRANT OPTION`.

The prior monolithic DBA proposal was replaced in this PR by separately staged schema, API/RH, sync/reconcile and importer SQL under `sql/admin/2026-11-29-staged/`. The importer schema uses typed dimensions and queryable MariaDB JSON, with natural-key uniqueness and per-record SHA-256. The standalone importer validates all source input before DB connection, keeps quarantine/approval states unchanged, compares natural keys plus complete JSON payload and hashes on apply, batches writes, and supports exact `import_id` rollback. Expected full source volume is 1,849,667 structured rows (92,664 migration operations; 1,696,917 concordance rows; 60,086 readiness rows). It never writes `archive` and stores no SQLite/ZIP/dump BLOB.

Complete read-only dry-runs passed for all three sources: migration 92,664 rows (92,366 `QUARANTINE`, 298 `ALREADY_APPLIED`), SHA-256 `a6ed14c902b9bec4e746c00aeb71aed225b9672363592cf5add3d57a3a242ef6`; concordance 1,696,917 rows including decompression/JSON validation of 1,695,104 timestamp records, SHA-256 `1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba`; readiness 60,086 rows across all seven output arrays, SHA-256 `cd1e069fdf228bd712fd436455735734c3e14bdc31c51033a89193a7f93b908c`. Total source rows are 1,849,667. No DB import or production grant change occurred.

The local production MariaDB service remains inactive and no DBA credential or remote capacity evidence is available. To validate compatibility without touching it, an isolated MariaDB 11.8.9 instance was initialized under `/tmp`, with networking disabled. The Stage 1 DDL created the four InnoDB audit tables. Stages 2–4 grant syntax ran against disposable stub tables and six isolated principals; `SHOW GRANTS` confirmed none had `GRANT OPTION`. An isolated one-row readiness fixture was imported twice using the actual importer; both runs resolved to import ID 1 and one stored row, with `ESTIMATED` and `UNAPPROVED` JSON state intact. The temporary server and fixture were shut down/removed after testing. The one-row test was not a production import. Five focused unit tests, Python compilation, `git diff --check`, and the tracked-file secret scan passed. The source dry-runs do not establish that equivalent evidence is absent from legacy audit/reconstruction tables; exact comparison by natural key and content remains a hard pre-import blocker, alongside remote tablespace/filesystem/binlog headroom. No clone of the remote production schema or production rollback execution is available. The full 1,849,667-row import remains unexecuted until a DBA completes that comparison, provisions the isolated tables, and supplies capacity evidence. The dedicated import/runbook docs describe the command, verification, and exact import-ID rollback.

### NAS and GitHub issues

The existing private NAS manifest remains 327 items, 4,103,522,192 logical bytes / 3,266,661,888 allocated bytes; no NFS/CIFS/SSH mount is present, no destination path or credentials were supplied, and no copy/deletion was attempted. A protocol-specific mount/copy/SHA-256/integrity/read-back runbook is now in [docs/nas-archive-transfer-2026-11-29.md](docs/nas-archive-transfer-2026-11-29.md). The 4.2 GB minimum destination capacity is derived from the existing manifest with a small margin; 5 GB is preferred.

Loucka_weather #69 and #223 now have redacted follow-up comments with current blocker facts and the staged account plan. They include no sensitive endpoint values, private file paths, row values, or credentials.

### Final snapshot after isolated tests

At the latest sample, `df -B1 /` reports 15,032,385,536 total / 9,890,299,904 used / 5,142,085,632 available (66%). The NFS/CIFS/SSHFS mount check returned no mounted NAS. `loucka-archive-sync.timer` remains scheduled; weekly and full reconciliation timers remain enabled. `systemctl --failed` lists the sync, weekly reconcile, and full reconcile oneshots, preserving their fail-closed/`REVIEW_REQUIRED` evidence. No failed state was cleared. The temporary MariaDB test server was shut down and its isolated data removed; the system MariaDB service remains inactive.

### GitHub review state (historical snapshot before final merge)

The audit-tool commit `b6520e1e0c252372de603c3bed6ddd70bd7562a9` and follow-up DBA preflight commit `77ab760f505c6a80b9b4ca2a530508d3f9093319` are pushed to PR [Meteo_audit #106](https://github.com/Boym323/Meteo_audit/pull/106); the remote ref was verified. At this snapshot GitHub reports the PR `OPEN` and `MERGEABLE`, and latest CI run [46264711077](https://github.com/Boym323/Meteo_audit/actions/runs/46264711077) passed syntax, unit/integration, and secret-scan jobs. Repository `AGENTS.md` requires human review and prohibits automatic PR merges, so #106 is prepared for manual merge and remains open. PR #100 is still open/conflicting with CI queued; do not close it until #106 is merged, then verify the unique source scripts on `main` and close #100 as superseded if the content comparison confirms no remaining unique required code.


### Verified duplicate cleanup

`/root/meteo-audit/FINAL_MIGRATION_MANIFEST_20261117.jsonl` and the canonical `/opt/meteo-audit/FINAL_MIGRATION_MANIFEST_20261117.jsonl` were confirmed byte-identical (SHA-256 `a6ed14c902b9bec4e746c00aeb71aed225b9672363592cf5add3d57a3a242ef6`, 128,967,733 logical bytes). A scoped search of systemd, cron, project scripts and consumers found no runtime dependency on the root copy; the only reference was this report. The root duplicate was removed; the canonical file remains and its SHA was rechecked. Its `st_blocks` allocation was 18,001 blocks (9,216,512 bytes). The immediately pre-delete `df` sample showed 9,835,249,664 bytes used / 5,197,135,872 available; after deletion it showed 9,659,088,896 used / 5,373,296,640 available, an observed 176,160,768-byte increase in available space and a change from 66% to 65%. Because that observed delta exceeds the file's `st_blocks` allocation, it is not attributed solely to this unlink; ZFS/container accounting and concurrent filesystem activity remain host-side verification items.

A repeat after the immediate unlink sample stabilized at 15,032,385,536 total, 9,825,157,120 used and 5,207,228,416 available (66%). Compared with the stable pre-delete sample, the net available-space increase was 8,912,896 bytes, close to the file's 9,216,512-byte `st_blocks` allocation. The one immediate post-delete sample showing an additional ~168 MiB free was transient and is not counted as reclaimed space. Current measured persistent disk gain is therefore approximately 8.9 MB; the overall percentage remains 66%.

## Operational close-out update — 2026-11-29

### GitHub source finalization

Meteo_audit PR #106 (`a7826cb`) merged first at `6644e56`; the resulting main CI passed (`46302838609`). PR #107 was updated against main at `bc29ccb`, both Python and MariaDB integration CI jobs passed (`46303110980`), and it merged at `976d314`. CI on the combined main commit also passed (`46303230081`). PR #100 was closed as superseded after comparing its diff with main: reusable scripts/tests were already present byte-for-byte; main has the safer capture-script version, which does not export database host or connection identities. Generated database and operation-level artifacts were intentionally not merged.

### Read-only MariaDB preflight

The service's existing credentials successfully connected to the existing MariaDB 11.8.6. The local MariaDB service is inactive. The existing server reports `server_id=1` and contains both production and reconstruction schemas; use only `loucka_reconstruction` and only after approval of the exact DDL/grant change. Do not require a new database instance. Existing v1 cursor/audit/verification tables are InnoDB (estimated metadata row counts 3, 7,136 and 2,628). The v2 schema objects and protected v2 procedure are not installed. Estimated schema allocation is about 2.26 GB for `loucka_reconstruction` and 0.81 GB for the production schema; `information_schema` sizes do not establish filesystem, tablespace, binlog or replica headroom.

The effective grants are a blocking security finding: `loucka_web_ro` has write/DDL permissions and `GRANT OPTION` on the reconstruction schema; the existing archive-target identity is wildcard-hosted and has global administrative privileges including `GRANT OPTION`. These are findings from read-only inspection; no grant, schema, credential, service, or meteorological data was changed. Do not reuse either account for new runtime roles or DDL. The read-only consumer review found `loucka_web_ro` in the API, RH preview, sync and reconcile units; the current archive-target credential is `loucka_audit`. Five additional audit CLIs read DB credential variables; their exact per-run identity must be mapped before any legacy account is changed. The staged grant plan now separates API/RH, sync, reconciliation, audit-source reads and audit-import writes. Keep legacy grants until each listed consumer is switched; revoke excess privileges only in a separately approved change. The observed MariaDB client source host for this LXC was recorded for the DBA out-of-band; verify it is stable before privately substituting it for the host placeholders. Internal addresses are intentionally omitted from public GitHub artifacts.

DB server filesystem capacity is still unverified because this LXC cannot inspect the remote DB host's data volume; backup/PBS status is out of scope and is not checked. No approved DBA credential was supplied; the current audit principal is overprivileged and must not be repurposed as the DBA identity. Use the existing MariaDB and `loucka_reconstruction`; do not create a DB server or LXC. Before any live DDL/grant, the DBA must report current schema/object state and available capacity, provide private admin access, confirm the service source host, and receive explicit approval of the exact SQL/grant diff and service window. No DDL, grant, audit import, or service cutover was attempted.

### NAS and documentation access

The source NAS manifest remains at 327 entries, but its single `final-database-backups/` path is excluded under the owner decision and was not inspected. The 326 audit-artifact entries total 3,767,324,795 logical bytes and 2,930,281,472 allocated bytes. No NFS/CIFS/SSHFS mount is present in the LXC; no destination, credentials or persistent export was available. No copy or local deletion was attempted. DokuWiki update was unavailable: this environment has no DokuWiki connector, local unit, mount, or endpoint supplied in this session. The repository runbook remains the operator procedure until an authenticated DokuWiki destination is supplied.
