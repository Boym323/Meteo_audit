-- Stage 4: apply after Stage 1 DDL and importer dry-run evidence.
CREATE USER 'loucka_audit_import'@'<importer-host>' IDENTIFIED BY '<PLACEHOLDER>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_import_source` TO 'loucka_audit_import'@'<importer-host>';
GRANT UPDATE (imported_rows,validation_status) ON `loucka_reconstruction`.`audit_import_source` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_migration_operation` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_concordance_evidence` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_readiness_result` TO 'loucka_audit_import'@'<importer-host>';
-- Child rows are insert-only. UPDATE on the registry is limited to import
-- progress/status. No DELETE/DDL/GRANT OPTION.
