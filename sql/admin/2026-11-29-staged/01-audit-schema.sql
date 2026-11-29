-- Stage 1: DBA-only DDL. Validate on an isolated MariaDB clone first.
-- Queryable typed columns accompany JSON metadata; no source file is stored as BLOB.
CREATE TABLE IF NOT EXISTS loucka_reconstruction.audit_import_source (
  import_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  source_kind VARCHAR(48) NOT NULL,
  source_sha256 BINARY(32) NOT NULL,
  source_label VARCHAR(255) NOT NULL,
  expected_rows BIGINT UNSIGNED NOT NULL,
  imported_rows BIGINT UNSIGNED NOT NULL DEFAULT 0,
  validation_status ENUM('PREFLIGHT','IMPORTING','COMPLETE','FAILED') NOT NULL,
  created_at_utc DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (import_id), UNIQUE KEY uq_audit_source (source_kind,source_sha256)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.audit_migration_operation (
  import_id BIGINT UNSIGNED NOT NULL,
  operation_id VARCHAR(191) NOT NULL,
  date_time BIGINT NOT NULL,
  variable VARCHAR(64) NOT NULL,
  operation VARCHAR(24) NOT NULL,
  final_status VARCHAR(48) NOT NULL,
  approval_status VARCHAR(48) NULL,
  audit_state VARCHAR(64) NULL,
  source_database VARCHAR(128) NULL,
  source_time VARCHAR(64) NULL,
  source_value LONGTEXT NULL,
  production_before_value LONGTEXT NULL,
  proposed_value LONGTEXT NULL,
  units VARCHAR(64) NULL,
  interval_value VARCHAR(64) NULL,
  reason TEXT NULL,
  row_sha256 BINARY(32) NOT NULL,
  metadata JSON NOT NULL,
  PRIMARY KEY (import_id,operation_id),
  KEY ix_audit_migration_natural (date_time,variable,operation),
  KEY ix_audit_migration_status (final_status,approval_status),
  CONSTRAINT fk_audit_migration_import FOREIGN KEY (import_id)
    REFERENCES loucka_reconstruction.audit_import_source(import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.audit_concordance_evidence (
  import_id BIGINT UNSIGNED NOT NULL,
  evidence_kind ENUM('field_rollup','snapshot_meta','timestamp_evidence') NOT NULL,
  natural_key VARCHAR(384) NOT NULL,
  date_time BIGINT NULL,
  local_year SMALLINT NULL,
  local_month CHAR(7) NULL,
  variable VARCHAR(64) NULL,
  target_us_units SMALLINT NULL,
  target_interval SMALLINT NULL,
  row_sha256 BINARY(32) NOT NULL,
  evidence JSON NOT NULL,
  PRIMARY KEY (import_id,evidence_kind,natural_key),
  KEY ix_audit_concordance_time (date_time,variable),
  KEY ix_audit_concordance_period (local_year,local_month,variable),
  CONSTRAINT fk_audit_concordance_import FOREIGN KEY (import_id)
    REFERENCES loucka_reconstruction.audit_import_source(import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS loucka_reconstruction.audit_readiness_result (
  import_id BIGINT UNSIGNED NOT NULL,
  output_kind VARCHAR(40) NOT NULL,
  period_key VARCHAR(16) NOT NULL,
  variable VARCHAR(64) NOT NULL,
  readiness VARCHAR(96) NULL,
  unit VARCHAR(32) NULL,
  row_sha256 BINARY(32) NOT NULL,
  metrics JSON NOT NULL,
  PRIMARY KEY (import_id,output_kind,period_key,variable),
  KEY ix_audit_readiness_status (output_kind,readiness,period_key,variable),
  CONSTRAINT fk_audit_readiness_import FOREIGN KEY (import_id)
    REFERENCES loucka_reconstruction.audit_import_source(import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
