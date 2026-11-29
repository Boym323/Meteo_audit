-- PROPOSAL ONLY. Do not execute on DEV or production before review/approval.
-- Separate synchronization cursor; the v1 cursor remains untouched.
-- Apply after PR #106 Stage 1 has installed the canonical v1-compatible
-- archive_sync_audit and archive_sync_verification tables. V2 writes its
-- INSERT evidence into those tables with a distinct batch_id prefix so the
-- existing weekly/full read-only reconcile jobs continue to validate every row.
-- Run as DBA in loucka_reconstruction after capacity, engine and privilege preflight.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_cursor (
  sync_name VARCHAR(64) NOT NULL PRIMARY KEY,
  watermark BIGINT UNSIGNED NOT NULL,
  last_cycle_id CHAR(64) NULL,
  pending_start BIGINT UNSIGNED NULL,
  pending_end BIGINT UNSIGNED NULL,
  updated_utc DATETIME(6) NOT NULL
) ENGINE=InnoDB;

INSERT INTO loucka_reconstruction.archive_sync_split_v2_cursor
  (sync_name, watermark, last_cycle_id, pending_start, pending_end, updated_utc)
VALUES ('gw3000-split-v2-fast', 1793286600, NULL, NULL, NULL, UTC_TIMESTAMP(6))
ON DUPLICATE KEY UPDATE sync_name=VALUES(sync_name);

-- Independent historical pass. A window is advanced only with its audit,
-- verification and cycle evidence in the same transaction.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_history_cursor (
  sync_name VARCHAR(64) NOT NULL PRIMARY KEY,
  pass_id CHAR(36) NULL,
  window_start BIGINT UNSIGNED NOT NULL,
  window_end BIGINT UNSIGNED NULL,
  captured_upper BIGINT UNSIGNED NULL,
  completed_pass_id CHAR(36) NULL,
  completed_pass_utc DATETIME(6) NULL,
  last_cycle_id CHAR(64) NULL,
  updated_utc DATETIME(6) NOT NULL
) ENGINE=InnoDB;

INSERT INTO loucka_reconstruction.archive_sync_split_v2_history_cursor
  (sync_name, window_start, updated_utc)
VALUES ('gw3000-split-v2-history', 1793286601, UTC_TIMESTAMP(6))
ON DUPLICATE KEY UPDATE sync_name=VALUES(sync_name);

-- Immutable source/target images and hashes. Only last_seen_utc/observations
-- are mutable on duplicate detection; resolution and approval are human-owned.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_conflict_ledger (
  conflict_key CHAR(64) NOT NULL PRIMARY KEY,
  sync_name VARCHAR(64) NOT NULL,
  dateTime BIGINT NOT NULL,
  reason_code VARCHAR(512) NOT NULL,
  source_row_sha256 CHAR(64) NOT NULL,
  target_row_sha256 CHAR(64) NOT NULL,
  last_seen_cycle_id CHAR(64) NOT NULL,
  source_row_json JSON NULL,
  target_row_json JSON NULL,
  approval_status VARCHAR(32) NOT NULL DEFAULT 'UNAPPROVED',
  resolution_status VARCHAR(32) NOT NULL DEFAULT 'OPEN',
  first_seen_utc DATETIME(6) NOT NULL,
  last_seen_utc DATETIME(6) NOT NULL,
  observations BIGINT UNSIGNED NOT NULL DEFAULT 1,
  KEY ix_split_conflict_open (resolution_status, first_seen_utc),
  KEY ix_split_conflict_timestamp (dateTime),
  CONSTRAINT ck_split_v2_approval CHECK (approval_status IN ('UNAPPROVED','APPROVED','REJECTED')),
  CONSTRAINT ck_split_v2_resolution CHECK (resolution_status IN ('OPEN','RESOLVED','WAIVED'))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_cycle (
  cycle_id CHAR(64) NOT NULL PRIMARY KEY,
  batch_id VARCHAR(128) NOT NULL UNIQUE,
  sync_name VARCHAR(64) NOT NULL,
  lane ENUM('FAST','HISTORY') NOT NULL,
  pass_id CHAR(36) NULL,
  window_start BIGINT UNSIGNED NOT NULL,
  window_end BIGINT UNSIGNED NOT NULL,
  captured_upper BIGINT UNSIGNED NOT NULL,
  previous_cursor BIGINT UNSIGNED NOT NULL,
  next_cursor BIGINT UNSIGNED NOT NULL,
  source_snapshot_sha256 CHAR(64) NOT NULL,
  conflict_set_sha256 CHAR(64) NOT NULL,
  inserted_count INT UNSIGNED NOT NULL,
  conflict_count INT UNSIGNED NOT NULL,
  duration_ms INT UNSIGNED NOT NULL,
  peak_rss_bytes BIGINT UNSIGNED NOT NULL,
  created_utc DATETIME(6) NOT NULL,
  KEY ix_split_cycle_created (created_utc)
) ENGINE=InnoDB;

-- Immutable per-cycle sightings preserve history when the shared ledger row's
-- last_seen fields advance in a later FAST or HISTORY cycle.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_cycle_conflict (
  cycle_id CHAR(64) NOT NULL,
  conflict_key CHAR(64) NOT NULL,
  source_row_sha256 CHAR(64) NOT NULL,
  target_row_sha256 CHAR(64) NOT NULL,
  recorded_utc DATETIME(6) NOT NULL,
  PRIMARY KEY (cycle_id, conflict_key),
  KEY ix_split_cycle_conflict_key (conflict_key)
) ENGINE=InnoDB;

-- Provision v1, v2 and read-only reconciliation grants only from
-- PR #106 sql/admin/2026-11-29-staged/03-sync-and-reconcile-grants.sql.
-- Run that staged grant script once, after this schema and the guarded
-- procedure have been installed. No runtime account may INSERT archive
-- directly, receive GRANT OPTION, or modify ledger approval/resolution fields.
-- DBA must verify no inherited/global GRANT OPTION and no UPDATE/DELETE on archive.

-- Rollback (only after stopping v2 and exporting/reviewing v2 evidence):
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cycle_conflict;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cycle;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_conflict_ledger;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_history_cursor;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cursor;
-- Do not drop or truncate the canonical v1/v2-shared audit/verification tables.
