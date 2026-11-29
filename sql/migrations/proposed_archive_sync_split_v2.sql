-- PROPOSAL ONLY. Do not execute on DEV or production before review/approval.
-- Separate synchronization cursor; the v1 cursor remains untouched.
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

CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_insert_audit (
  cycle_id CHAR(64) NOT NULL,
  dateTime BIGINT NOT NULL,
  source_row_sha256 CHAR(64) NOT NULL,
  row_json JSON NOT NULL,
  created_utc DATETIME(6) NOT NULL,
  PRIMARY KEY (cycle_id, dateTime),
  UNIQUE KEY uq_split_v2_insert_timestamp (dateTime)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_verification (
  cycle_id CHAR(64) NOT NULL PRIMARY KEY,
  inserted_count INT UNSIGNED NOT NULL,
  source_snapshot_sha256 CHAR(64) NOT NULL,
  conflict_set_sha256 CHAR(64) NOT NULL,
  target_postimage_sha256 CHAR(64) NOT NULL,
  verified_utc DATETIME(6) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_split_v2_cycle (
  cycle_id CHAR(64) NOT NULL PRIMARY KEY,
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

-- Dedicated v2 runtime account only; exact host/user must be selected by DBA.
-- No GRANT OPTION, DDL, direct INSERT/DELETE/UPDATE on archive, or access to approval columns.
-- GRANT SELECT ON `pocasi-loucka.eu`.archive TO '<split_user>'@'<exact-host>';
-- Install proposed_archive_sync_split_v2_guard.sql first.
-- GRANT SELECT ON loucka_reconstruction.archive TO '<split_user>'@'<exact-host>';
-- GRANT EXECUTE ON PROCEDURE loucka_reconstruction.gw3000_insert_split_v2 TO '<split_user>'@'<exact-host>';
-- GRANT SELECT ON loucka_reconstruction.archive_sync_split_v2_cursor TO '<split_user>'@'<exact-host>';
-- GRANT UPDATE (watermark,last_cycle_id,updated_utc) ON loucka_reconstruction.archive_sync_split_v2_cursor TO '<split_user>'@'<exact-host>';
-- GRANT SELECT ON loucka_reconstruction.archive_sync_split_v2_conflict_ledger TO '<split_user>'@'<exact-host>';
-- GRANT INSERT (sync_name,conflict_key,dateTime,reason_code,source_row_sha256,target_row_sha256,last_seen_cycle_id,source_row_json,target_row_json,first_seen_utc,last_seen_utc,observations) ON loucka_reconstruction.archive_sync_split_v2_conflict_ledger TO '<split_user>'@'<exact-host>';
-- GRANT UPDATE (`last_seen_utc`,`last_seen_cycle_id`,`observations`) ON loucka_reconstruction.archive_sync_split_v2_conflict_ledger TO '<split_user>'@'<exact-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_split_v2_insert_audit TO '<split_user>'@'<exact-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_split_v2_verification TO '<split_user>'@'<exact-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_split_v2_cycle TO '<split_user>'@'<exact-host>';
-- SHOW GRANTS FOR '<split_user>'@'<exact-host>';
-- DBA must verify no inherited/global GRANT OPTION and no UPDATE/DELETE on archive.

-- Rollback (only after stopping v2 and exporting/reviewing v2 evidence):
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cycle;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_verification;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_insert_audit;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_conflict_ledger;
-- DROP TABLE loucka_reconstruction.archive_sync_split_v2_cursor;
