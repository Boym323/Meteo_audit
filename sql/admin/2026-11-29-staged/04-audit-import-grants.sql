-- Stage 4: audit tool reader and evidence importer.
-- Apply on the existing MariaDB after the audit tables exist and after the
-- exact DDL/grant change is approved. Replace host/secrets privately.
CREATE USER 'loucka_audit_source_ro'@'<audit-host>' IDENTIFIED BY '<PLACEHOLDER>';
GRANT SELECT ON `pocasi-loucka.eu`.* TO 'loucka_audit_source_ro'@'<audit-host>';
GRANT SELECT ON `pocasi-loucka.eu_GW1000`.* TO 'loucka_audit_source_ro'@'<audit-host>';
GRANT SELECT ON `pocasi-loucka.eu_old`.* TO 'loucka_audit_source_ro'@'<audit-host>';
GRANT SELECT ON `old_weewx`.* TO 'loucka_audit_source_ro'@'<audit-host>';
GRANT SELECT ON `weewx_WH1080`.* TO 'loucka_audit_source_ro'@'<audit-host>';
GRANT SELECT ON `loucka_reconstruction`.* TO 'loucka_audit_source_ro'@'<audit-host>';

-- The separate importer writes only the four audit evidence tables below.
CREATE USER 'loucka_audit_import'@'<importer-host>' IDENTIFIED BY '<PLACEHOLDER>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_import_source` TO 'loucka_audit_import'@'<importer-host>';
GRANT UPDATE (imported_rows,validation_status) ON `loucka_reconstruction`.`audit_import_source` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_migration_operation` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_concordance_evidence` TO 'loucka_audit_import'@'<importer-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`audit_readiness_result` TO 'loucka_audit_import'@'<importer-host>';
-- Do not grant either identity UPDATE/DELETE/DDL, archive writes, approval
-- changes, or GRANT OPTION beyond the explicit registry progress columns.
-- Rollback only after audit-tool/import consumers have been switched:
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_audit_source_ro'@'<audit-host>';
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_audit_import'@'<importer-host>';
-- DROP USER 'loucka_audit_source_ro'@'<audit-host>';
-- DROP USER 'loucka_audit_import'@'<importer-host>';
-- Child rows are insert-only. UPDATE on the registry is limited to import
-- progress/status. No DELETE/DDL/GRANT OPTION.
