# Final storage and audit archival report

**Audit date:** 2026-11-29 (Europe/Prague). **Target:** `zl-dev-frontendPocasi`, LXC 117. This work preserved the production WeeWX source archive and all original measurements. No weather calculations, reconstruction runs, imports, grants, schemas or weather values were changed.

## State before and after

| Measure | Before | After | Result |
|---|---:|---:|---|
| Root filesystem | ZFS subvolume, 14 GiB, `df -h` 9.7 GiB used / 4.4 GiB free | 9.2 GiB used / 4.9 GiB free | Approximately 0.5 GiB net recovery after delayed block-accounting update; rounded values are approximate |
| Journal | 332.1 MiB | 138.6 MiB | 193.5 MiB vacuumed; 30-day/150-MB limit configured |
| npm cache | 194,516,490 logical bytes | 63 KiB | npm's cache cleaner completed |
| pip cache | 67,776,769 logical bytes | absent | Removed directly; pip was not installed |
| Codex plugin staging tree | 84,097,394 logical / 79,689,728 allocated bytes | 1.5 KiB `.tmp` remains | Temporary mirror removed; active plugins retained |
| Total selected cleanup candidates | ~330 MiB logical caches/staging plus 193.5 MiB archived journal | — | `df -h` now reports about 0.5 GiB net relief; exact physical delta unavailable because a byte-precise pre-cleanup baseline and ZFS host properties were not captured |

`df -h` uses coarse rounding (0.1 GiB); after cleanup early measurements initially appeared unchanged, then later showed 9.2/4.9 GiB, consistent with delayed block accounting/reclamation. This is about 0.5 GiB net by rounded figures, not an exact byte delta because a byte-precise pre-cleanup baseline was not captured. The journal made fresh writes during verification. `lsof +L1` found no open deleted files. The root filesystem is ZFS-backed and its mount advertises `noatime`; `zfs` is unavailable in the unprivileged LXC, so snapshot retention, dataset compression, quota/refquota and host-side pool allocation cannot be measured here. APT cache had only 66 KiB; its prior cleanup was too small to move rounded `df`. Current NPM/PIP cleanup should be checked with `du`, while `df` reflects ZFS dataset accounting and possible snapshot-held blocks.

## Inventory and duplicate detection

An internal detailed file-level inventory was generated for 15,048 files across the five audit workspaces and root audit checkout, excluding `.git`, virtualenvs, `node_modules` and bytecode. To avoid publishing private absolute paths, per-file hashes, historical evidence and internal addresses to this public repository, `reports/2026-11-29-audit-file-inventory.csv` contains only 82 aggregate groups by workspace category, extension and upstream-index tracking. The secure detailed inventory remains on the LXC and is not included in Git. No row is a deletion authorization.

Confirmed exact-content duplicates include:

- `/opt/meteo-audit/FINAL_MIGRATION_MANIFEST_20261117.jsonl` and `/root/meteo-audit/FINAL_MIGRATION_MANIFEST_20261117.jsonl`: both 128,967,733 bytes, SHA-256 `a6ed14c902b9bec4e746c00aeb71aed225b9672363592cf5add3d57a3a242ef6`.
- CHMI 2018 raw series are duplicated in `/opt/meteo-audit/data/chmi-2018/raw/` and `chmi-priority-temperature/raw/` for overlapping months; exact per-file SHA matches were observed.
- Multiple source-gap exports and release evidence are byte duplicates inside `/root/meteo-audit`; these are retained pending archive and project owner policy.

Core preserved artifacts:

| Artifact | Size / allocated | SHA-256 / verification |
|---|---:|---|
| `historical_value_concordance.sqlite` | 1,663,004,672 / 1,359,569,408 bytes | `1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba`; SQLite `quick_check=ok`, 4 tables, DELETE journal mode, 406,007 pages, freelist 0 |
| `loucka_historical_provenance_completion_v1.zip` | 1,239,004,867 / 1,239,847,424 bytes | `6865afc0a4ee9801e67187fa4ddf56ddbbd92e5e5d37ac62ce7cb99d7f6d5ae3`; 30 entries, full integrity pass |
| `loucka_migration_final_handoff_20261117.zip` | 15,667,437 / 15,544,832 bytes | `9b5fc2245087bf0256558c2e5372cc2d5dd0ec050bf500a63a5ba1917a23d44b`; 33 entries, full integrity pass |
| `loucka_reconstruction-20261124.sql.gz` | 336,197,397 / 336,380,416 bytes | `2ca58ceac5729d1411f8515509aa980b8a783e2d9d34fdd57b6b86cb5277c806`; gzip CRC/read-header pass; restore not tested |

There is no mounted NAS/NFS/SMB/SSHFS or other approved persistent archive. All shown paths are on the LXC ZFS root. Consequently none of the large audit databases, packages, exports, backups or duplicate manifests was deleted.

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

Relevant existing remotes are `Boym323/Loucka_weather` for the web/service and `Boym323/Meteo_audit` for audit code. `/opt/meteo-audit`, `/opt/meteo-audit-issue26`, `/opt/meteo-pressure-chmi`, `/opt/meteo-pressure-whpilot` and `/root/meteo-audit` are separate worktrees/clones pointing at `Meteo_audit`. Their code branches have upstream history, but large local evidence is untracked or modified. The main/root worktrees have many unrelated, sensitive or bulky untracked files and were not pushed. Only this report and safe, anonymized operational artifacts were submitted.

- `Meteo_audit` PR [#101](https://github.com/Boym323/Meteo_audit/pull/101), branch `codex/storage-audit-finalization-20261129`, current commit `8f0ef83453d00122e5a3c5742c16808f14f5ed9a`, open and mergeable, not merged.
- `Loucka_weather` PR [#222](https://github.com/Boym323/Loucka_weather/pull/222), branch `codex/storage-audit-context-20261129`, commit `36ee061ad19daa502358f66ba22930190b1567bd`, open and mergeable, not merged.
- GitHub connector reports no Actions workflow runs for either PR head. Local tests and operational audits are documented above; GitHub CI is therefore not claimed as passed.

Before GitHub publication, the new report/scripts were checked for credentials, private host addresses and raw logs. `.gitignore` was extended for SQLite WAL/SHM sidecars. The web repo uses a clean worktree for a context note. No database dump, raw export, private address, credential, environment file, Codex history or large dataset is included.

## Actions and validation

Removed only: NPM cache, PIP cache, `/root/.codex/.tmp/plugins` (temporary plugin staging checkout), and archived journals older than the 30-day window. Set `/etc/systemd/journald.conf.d/60-loucka-retention.conf` to `SystemMaxUse=150M` and `MaxRetentionSec=30day`. `systemd-journald` restarted and reports 138.6 MiB current use. Existing Codex sessions/database and both installed Codex binary versions remain.

Read-only validation:

- `deploy/lxc/site-readiness-audit.sh`: PASS with no critical local blocker. It matched local/public deployment at `67e5a02`; local and public health APIs returned 200; archive/live/GW3000/camera/CHMI source freshness was healthy; enabled timers, FFmpeg, MP4, disk/memory and port exposure were checked.
- `deploy/lxc/preview-operations-check.sh`: 0 FAIL, 1 WARN. Sync timer and nftables checks pass, local/repo/public SHA match. Actual post-reboot firewall persistence, remote MariaDB ACL and full backend rollback remain unverified.
- Final local and public `/api/v1/readyz` returned `ready=true`, with API/archive/live/camera all `ok`. Ten relevant weather/ADS-B timers were listed; all four main services (API, RH preview, pressure preview, Nginx) active; `systemctl --failed` empty.
- SQLite quick check passed; both ZIP tests passed; gzip CRC/read test passed; manifest duplicate SHA matched; no open deleted file was found.
- No meteorological tests or recomputation were run, by design.

## Restore procedure

1. Obtain an approved durable archive path first; copy artifacts without removing originals.
2. Verify target SHA-256 against `reports/2026-11-29-audit-file-inventory.csv`; read every ZIP entry, run SQLite read-only `PRAGMA quick_check`, and fully decompress gzip to a scratch sink.
3. For SQLite, use SQLite backup API or a quiescent/checkpointed source; record and include any `-wal`/`-shm` state. Do not copy a live database file alone if WAL mode is active.
4. Restore the MariaDB dump only to a newly created isolated test instance, never production, and validate table/count/hash evidence before declaring recovery.
5. Recover audit source code from the matching GitHub commit/PR and dependencies from the pinned lockfiles; rerun the documented tests offline or against an isolated fixture.
6. Re-point no service automatically. Validate service owner, path and readiness separately before any operator-approved activation.

## ZFS host-only read-only checks

Run on the Proxmox host (replace CTID only if independently confirmed; current container is 117):

```sh
zfs get -H -o name,property,value compression,compressratio,quota,refquota,used,available,usedbysnapshots,usedbydataset rpool/data/subvol-117-disk-0
zfs list -t snapshot -o name,creation,used,refer rpool/data/subvol-117-disk-0
pct config 117
```

These are read-only. Do not destroy snapshots, backups or resize the disk without explicit approval.

## Remaining blockers and risks

- No approved NAS/persistent archive is mounted. All primary audit data remains on one LXC ZFS dataset, so restore resilience is not established.
- The detailed 15,048-row path/hash inventory is intentionally retained only on the LXC due to private paths and possible internal addresses. The committed CSV is aggregate only; re-run the internal audit under controlled access before any future deletion. No safe-delete candidate was acted on.
- Root-only DB grant visibility is limited to schemas exposed to the configured read-only account. Unlisted schemas and effective grants were not inferred.
- Final migration decisions for 92,366 quarantined items are not fully stored as structured rows in the live DB; database import awaits schema/grant approval.
- Database backup restoreability and Proxmox/PBS backups are not certified here.
- Release/camera retention needs owner-approved policy; Codex old binary pruning has no supported safe command identified.
- ZFS snapshots, compression and quotas require host commands above.
- GitHub branches and PR metadata were verified remotely. CI has no runs for these heads, so repository Actions validation remains unavailable. PRs remain open pending normal review/merge.
