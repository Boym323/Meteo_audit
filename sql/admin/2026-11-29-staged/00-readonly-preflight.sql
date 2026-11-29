-- DBA read-only preflight. Run in a private authorized session before Stage 1.
-- Do not capture credential material or publish internal host values.
SELECT VERSION() AS mariadb_version,
       @@innodb_page_size AS innodb_page_size,
       @@max_allowed_packet AS max_allowed_packet,
       @@log_bin AS binary_logging_enabled,
       @@innodb_file_per_table AS innodb_file_per_table;

SELECT TABLE_SCHEMA,TABLE_NAME,ENGINE,TABLE_ROWS,DATA_LENGTH,INDEX_LENGTH,
       DATA_FREE,CREATE_OPTIONS
FROM information_schema.TABLES
WHERE TABLE_SCHEMA IN ('loucka_reconstruction','pocasi-loucka.eu')
ORDER BY TABLE_SCHEMA,TABLE_NAME;

SELECT TABLE_SCHEMA,TABLE_NAME,ORDINAL_POSITION,COLUMN_NAME,COLUMN_TYPE,
       IS_NULLABLE,COLUMN_DEFAULT,EXTRA
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA='loucka_reconstruction'
  AND TABLE_NAME IN ('archive','archive_sync_cursor','archive_sync_audit',
                     'archive_sync_verification','reconstruction_changes',
                     'reconstruction_batches','reconstruction_candidates',
                     'audit_import_source','audit_migration_operation',
                     'audit_concordance_evidence','audit_readiness_result')
ORDER BY TABLE_NAME,ORDINAL_POSITION;

-- DBA runs privately after confirming the exact legacy account host:
-- SHOW GRANTS FOR '<legacy-user>'@'<exact-host>';
-- SHOW GRANTS FOR '<current-target-user>'@'<exact-host>';
