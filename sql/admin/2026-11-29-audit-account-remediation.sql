-- DBA-only change proposal. NOT EXECUTED.
-- Review in a maintenance window and replace every <...> placeholder privately.
-- No password, password hash, host address, or production data is embedded here.
--
-- Preconditions:
--   * Confirm MariaDB version supports the DDL below and InnoDB/utf8mb4.
--   * Confirm free tablespace/filesystem/quota capacity for expected import,
--     indexes, temporary space, binary logs and replicas.
--   * Run on an isolated clone first; capture SHOW CREATE TABLE and grants.
--   * Confirm all referenced source tables still exist.
--   * Do not revoke or alter the shared principal in this script.
--   * No service configuration is switched by executing this SQL.
--
-- The current API principal is also used by RH preview and archive sync/reconcile
-- services. Provision distinct identities first. Cut over only the API after
-- staging query validation; then migrate each other consumer independently.

-- ---------- PRE-FLIGHT (read-only) ----------
SELECT VERSION() AS mariadb_version;
SELECT @@character_set_server AS server_charset,
       @@collation_server AS server_collation,
       @@innodb_file_per_table AS innodb_file_per_table;
SELECT TABLE_SCHEMA, TABLE_NAME, ENGINE, TABLE_COLLATION
FROM information_schema.TABLES
WHERE (TABLE_SCHEMA = 'pocasi-loucka.eu' AND
       TABLE_NAME IN (
         'archive','archive_day_ET','archive_day_ET24','archive_day_UV',
         'archive_day_altimeter','archive_day_appTemp','archive_day_barometer',
         'archive_day_cloudbase','archive_day_dayET','archive_day_dewpoint',
         'archive_day_extraHumid1','archive_day_extraHumid2','archive_day_extraTemp1',
         'archive_day_extraTemp2','archive_day_heatindex','archive_day_humidex',
         'archive_day_inDewpoint','archive_day_inHumidity','archive_day_inTemp',
         'archive_day_lightning_distance','archive_day_lightning_disturber_count',
         'archive_day_lightning_noise_count','archive_day_lightning_strike_count',
         'archive_day_luminosity','archive_day_maxSolarRad','archive_day_outEquiTemp',
         'archive_day_outHumidity','archive_day_outTemp','archive_day_pm25_1',
         'archive_day_pressure','archive_day_radiation','archive_day_rain',
         'archive_day_rainRate','archive_day_soilTemp1','archive_day_soilTemp2',
         'archive_day_soilTemp3','archive_day_soilTemp4','archive_day_soilTemp5',
         'archive_day_soilTemp6','archive_day_wbgt','archive_day_wind',
         'archive_day_windDir','archive_day_windGust','archive_day_windGustDir',
         'archive_day_windchill','archive_day_windrun'))
   OR (TABLE_SCHEMA = 'loucka_reconstruction' AND TABLE_NAME IN
       ('audit_import_source','audit_final_migration_decision',
        'audit_historical_value_concordance','audit_statistical_readiness'))
ORDER BY TABLE_SCHEMA, TABLE_NAME;

-- Stop if any expected API daily table is absent or an existing audit table
-- has an unexpected definition. Compare the result with the reviewed allowlist.

-- ---------- DEDICATED PRINCIPALS ----------
-- Use a host value pinned to the actual API workload by the DBA, not '%'.
-- Provision secrets out-of-band through the approved secret manager.
CREATE USER 'loucka_api_ro'@'<approved-api-source-host>'
  IDENTIFIED BY '<secret-from-approved-secret-manager>';
CREATE USER 'loucka_audit_import'@'<approved-importer-source-host>'
  IDENTIFIED BY '<secret-from-approved-secret-manager>';

-- API gets SELECT only on archive and the 45 existing daily summary tables.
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

-- The audit principal reads the source archive and the specific reconstruction
-- ledgers used by the existing content-equivalence preflight. It has no access
-- to the API's daily summary tables or unrelated schemas. It may write only the
-- four new audit tables; DELETE is solely for source-fingerprint rollback.
GRANT SELECT ON `pocasi-loucka.eu`.`archive`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_audit`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT ON `loucka_reconstruction`.`reconstruction_batches`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT ON `loucka_reconstruction`.`reconstruction_candidates`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT ON `loucka_reconstruction`.`reconstruction_changes`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
CREATE TABLE `loucka_reconstruction`.`audit_import_source` (
  import_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  source_kind VARCHAR(64) NOT NULL,
  source_sha256 BINARY(32) NOT NULL,
  source_label VARCHAR(255) NOT NULL,
  source_row_count BIGINT UNSIGNED NOT NULL,
  schema_version VARCHAR(32) NOT NULL,
  captured_at DATETIME(6) NULL,
  imported_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  importer VARCHAR(128) NOT NULL,
  validation_status VARCHAR(32) NOT NULL,
  validation_summary JSON NOT NULL,
  PRIMARY KEY (import_id),
  UNIQUE KEY uq_audit_import_source (source_kind, source_sha256)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `loucka_reconstruction`.`audit_final_migration_decision` (
  import_id BIGINT UNSIGNED NOT NULL,
  natural_key VARBINARY(512) NOT NULL,
  operation_id VARCHAR(191) NOT NULL,
  row_sha256 BINARY(32) NOT NULL,
  raw_payload MEDIUMBLOB NOT NULL,
  PRIMARY KEY (import_id, natural_key),
  UNIQUE KEY uq_audit_migration_op (import_id, operation_id),
  CONSTRAINT fk_audit_migration_source FOREIGN KEY (import_id)
    REFERENCES `loucka_reconstruction`.`audit_import_source` (import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `loucka_reconstruction`.`audit_historical_value_concordance` (
  import_id BIGINT UNSIGNED NOT NULL,
  natural_key VARBINARY(512) NOT NULL,
  row_sha256 BINARY(32) NOT NULL,
  raw_payload MEDIUMBLOB NOT NULL,
  PRIMARY KEY (import_id, natural_key),
  CONSTRAINT fk_audit_concordance_source FOREIGN KEY (import_id)
    REFERENCES `loucka_reconstruction`.`audit_import_source` (import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `loucka_reconstruction`.`audit_statistical_readiness` (
  import_id BIGINT UNSIGNED NOT NULL,
  output_kind VARCHAR(64) NOT NULL,
  natural_key VARBINARY(512) NOT NULL,
  row_sha256 BINARY(32) NOT NULL,
  raw_payload MEDIUMBLOB NOT NULL,
  PRIMARY KEY (import_id, output_kind, natural_key),
  CONSTRAINT fk_audit_readiness_source FOREIGN KEY (import_id)
    REFERENCES `loucka_reconstruction`.`audit_import_source` (import_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

GRANT SELECT, INSERT, DELETE ON `loucka_reconstruction`.`audit_import_source`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT UPDATE (validation_status, validation_summary) ON `loucka_reconstruction`.`audit_import_source`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT, INSERT, DELETE ON `loucka_reconstruction`.`audit_final_migration_decision`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT, INSERT, DELETE ON `loucka_reconstruction`.`audit_historical_value_concordance`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';
GRANT SELECT, INSERT, DELETE ON `loucka_reconstruction`.`audit_statistical_readiness`
  TO 'loucka_audit_import'@'<approved-importer-source-host>';

-- Import is still gated on an isolated schema validation, server capacity
-- evidence and a full natural-key + content-hash comparison against existing
-- ledgers. Do not run the data importer based on this DDL alone.

SHOW GRANTS FOR 'loucka_api_ro'@'<approved-api-source-host>';
SHOW GRANTS FOR 'loucka_audit_import'@'<approved-importer-source-host>';

-- ---------- API CUTOVER RUNBOOK (operator executed separately) ----------
-- 1. Create the new secret in the approved secret manager, not in shell history.
-- 2. In staging, use only loucka_api_ro and exercise all API metric queries.
-- 3. Confirm no DML, DDL, GRANT OPTION, or access to loucka_reconstruction.
-- 4. Prepare /etc/loucka-weather/api-ro.env, mode 0600, with the existing
--    WEATHER_DB_HOST/PORT/SCHEMA keys and the new user/secret. Keep the previous
--    /etc/loucka-weather/api.env untouched; RH preview and archive sync/reconcile
--    use it and must retain their old identity until separately migrated.
-- 5. In a reviewed host config change, add a systemd drop-in for
--    loucka-weather-api.service with EnvironmentFile=/etc/loucka-weather/api-ro.env.
--    Verify systemctl show loucka-weather-api.service -p EnvironmentFiles and
--    confirm no other service loads api-ro.env.
-- 6. During an approved service window, daemon-reload, restart only the API,
--    check local/public readiness and every API metric route, then inspect
--    effective grants with DBA credentials. Do not restart other services.
-- Rollback: restore the API drop-in's previous EnvironmentFile, daemon-reload,
-- restart API only, verify readiness. Keep the prior config and user until the
-- new connection has passed the agreed soak period.
-- Do not revoke/alter the shared user as part of this migration.

-- ---------- RETIRE EXCESS PRIVILEGES ON LEGACY SHARED PRINCIPAL ----------
-- Run only after ALL consumers above have been separately migrated and tested,
-- a private DBA session has confirmed the exact legacy account host, and its
-- complete SHOW GRANTS output has been saved securely for rollback. The current
-- LXC confirms API, RH preview and archive sync/reconcile consume that identity.
-- This revokes every privilege but leaves the legacy account present; do not
-- execute until those consumers no longer depend on it.
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM
--   '<confirmed-legacy-user>'@'<confirmed-legacy-account-host>';
-- Verify afterward with SHOW GRANTS in the DBA session. Rollback only by
-- restoring the exact pre-change SHOW GRANTS statements from the private record.

-- ---------- ROLLBACK (DBA reviewed; only newly added rows/users) ----------
-- Delete imported rows by the exact import_id(s) assigned to this run, then
-- delete matching audit_import_source rows. Verify no external FK references.
-- Do not use broad DELETE predicates. DDL rollback (DROP of these four named
-- tables only, in child-to-parent order) is separate because DDL auto-commits.
-- DROP TABLE `loucka_reconstruction`.`audit_statistical_readiness`;
-- DROP TABLE `loucka_reconstruction`.`audit_historical_value_concordance`;
-- DROP TABLE `loucka_reconstruction`.`audit_final_migration_decision`;
-- DROP TABLE `loucka_reconstruction`.`audit_import_source`;
-- DROP USER 'loucka_audit_import'@'<approved-importer-source-host>';
-- DROP USER 'loucka_api_ro'@'<approved-api-source-host>';
