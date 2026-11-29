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

-- Grant proposal for a dedicated operational identity; replace both placeholders
-- only after the exact account host has been approved. The sync account receives
-- SELECT on source/target, UPDATE cursor, INSERT audit/verification and EXECUTE
-- on the frozen routine. It receives no archive INSERT/UPDATE/DELETE and no DDL.
-- The locked routine definer alone receives allowlist SELECT and archive INSERT.
-- GRANT SELECT ON `pocasi-loucka.eu`.archive TO '<sync_user>'@'<exact-host>';
-- GRANT SELECT ON loucka_reconstruction.archive TO '<sync_user>'@'<exact-host>';
-- GRANT SELECT,UPDATE ON loucka_reconstruction.archive_sync_cursor TO '<sync_user>'@'<exact-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_audit TO '<sync_user>'@'<exact-host>';
-- GRANT SELECT,INSERT ON loucka_reconstruction.archive_sync_verification TO '<sync_user>'@'<exact-host>';
-- GRANT EXECUTE ON PROCEDURE loucka_reconstruction.gw3000_insert_frozen_archive TO '<sync_user>'@'<exact-host>';
-- No archive trigger is created. Other authorized identities retain their existing archive INSERT paths.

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

-- Operational account receives SELECT, INSERT only on verification evidence;
-- archive writes are via EXECUTE on the frozen procedure only.
