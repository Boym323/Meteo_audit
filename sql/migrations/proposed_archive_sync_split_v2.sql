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
  updated_utc DATETIME(6) NOT NULL
) ENGINE=InnoDB;

INSERT INTO loucka_reconstruction.archive_sync_split_v2_cursor
  (sync_name, watermark, last_cycle_id, updated_utc)
VALUES ('gw3000-split-v2', 1793286600, NULL, UTC_TIMESTAMP(6))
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
  previous_cursor BIGINT UNSIGNED NOT NULL,
  next_cursor BIGINT UNSIGNED NOT NULL,
  source_snapshot_sha256 CHAR(64) NOT NULL,
  conflict_set_sha256 CHAR(64) NOT NULL,
  inserted_count INT UNSIGNED NOT NULL,
  conflict_count INT UNSIGNED NOT NULL,
  created_utc DATETIME(6) NOT NULL,
  KEY ix_split_cycle_created (created_utc)
) ENGINE=InnoDB;

-- Reuse PR #106's source reader identity. Create a separate v2 target writer
-- in the unified DBA plan; do not alter the v1 writer or API identity.
-- No GRANT OPTION, DDL, DELETE, UPDATE on archive, or access to approval columns.
-- GRANT SELECT ON `pocasi-loucka.eu`.archive TO 'loucka_archive_source_ro'@'<approved-source-host>';
-- GRANT SELECT ON loucka_reconstruction.archive TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT INSERT ON loucka_reconstruction.archive TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT ON loucka_reconstruction.archive_sync_cursor TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT,UPDATE (watermark,last_batch_id,updated_utc) ON loucka_reconstruction.archive_sync_cursor TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_audit TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_verification TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT ON loucka_reconstruction.archive_sync_split_v2_cursor TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT UPDATE (watermark,last_cycle_id,updated_utc) ON loucka_reconstruction.archive_sync_split_v2_cursor TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_split_v2_conflict_ledger TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT UPDATE (last_seen_utc,last_seen_cycle_id,observations) ON loucka_reconstruction.archive_sync_split_v2_conflict_ledger TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_split_v2_cycle TO 'loucka_archive_v2_writer'@'<approved-target-host>';
-- SHOW GRANTS FOR 'loucka_archive_v2_writer'@'<approved-target-host>';
-- DBA must verify no inherited/global GRANT OPTION and no UPDATE/DELETE on archive.

-- Rollback (only after stopping v2 and exporting/reviewing v2 evidence):
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cycle;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_conflict_ledger;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cursor;
-- Do not drop or truncate the canonical v1/v2-shared audit/verification tables.
