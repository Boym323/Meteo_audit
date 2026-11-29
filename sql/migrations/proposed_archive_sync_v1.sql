-- PROPOSAL ONLY. Do not apply without separate owner approval for deploy.
-- Run by a schema owner in loucka_reconstruction. All tables are InnoDB.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_cursor (
  sync_name VARCHAR(64) NOT NULL PRIMARY KEY,
  watermark BIGINT UNSIGNED NOT NULL,
  last_batch_id VARCHAR(128) NULL,
  updated_utc DATETIME(6) NOT NULL
) ENGINE=InnoDB;

INSERT INTO loucka_reconstruction.archive_sync_cursor
  (sync_name, watermark, last_batch_id, updated_utc)
VALUES ('gw3000-insert-only-v1', 1793286600, NULL, UTC_TIMESTAMP(6))
ON DUPLICATE KEY UPDATE sync_name = VALUES(sync_name);

CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_audit (
  audit_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  batch_id VARCHAR(128) NOT NULL,
  dateTime BIGINT NOT NULL,
  source_schema VARCHAR(64) NOT NULL,
  target_schema VARCHAR(64) NOT NULL,
  source_row_sha256 CHAR(64) NOT NULL,
  verified_target_postimage_sha256 CHAR(64) NULL,
  row_json JSON NOT NULL,
  created_utc DATETIME(6) NOT NULL,
  UNIQUE KEY uq_sync_audit_batch_timestamp (batch_id, dateTime),
  KEY ix_sync_audit_timestamp (dateTime)
) ENGINE=InnoDB;

-- All application grants are centralized in
-- sql/admin/2026-11-29-staged/03-sync-and-reconcile-grants.sql after PR #107's
-- v2 schema/routine is installed. Do not apply another grant set from here.
-- The locked routine definer alone receives source SELECT and archive INSERT.

-- Append-only post-commit evidence. The immutable audit rows are created in the
-- archive transaction; this table is appended only after an independent readback.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.archive_sync_verification (
  verification_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  batch_id VARCHAR(128) NOT NULL,
  row_count INT UNSIGNED NOT NULL,
  source_payload_sha256 CHAR(64) NOT NULL,
  verified_target_postimage_sha256 CHAR(64) NOT NULL,
  verified_utc DATETIME(6) NOT NULL,
  UNIQUE KEY uq_archive_sync_verification_batch (batch_id)
) ENGINE=InnoDB;

-- Operational grants are defined only in the unified staged grant file above.
