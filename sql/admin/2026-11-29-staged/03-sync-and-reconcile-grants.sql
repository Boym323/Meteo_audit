-- Stage 3: account grants for the existing archive-sync/reconcile scripts.
CREATE USER 'loucka_archive_source_ro'@'<sync-source-host>' IDENTIFIED BY '<PLACEHOLDER>';
CREATE USER 'loucka_archive_writer'@'<sync-target-host>' IDENTIFIED BY '<PLACEHOLDER>';
CREATE USER 'loucka_archive_reconcile_ro'@'<reconcile-host>' IDENTIFIED BY '<PLACEHOLDER>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_archive_source_ro'@'<sync-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_archive_reconcile_ro'@'<reconcile-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT INSERT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT, UPDATE ON `loucka_reconstruction`.`archive_sync_cursor` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_audit` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_verification` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_reconcile_ro'@'<reconcile-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_cursor` TO 'loucka_archive_reconcile_ro'@'<reconcile-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_audit` TO 'loucka_archive_reconcile_ro'@'<reconcile-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_verification` TO 'loucka_archive_reconcile_ro'@'<reconcile-host>';
-- Full reconcile can use this same read-only identity for source+target.
-- Writer deliberately has no DELETE, DDL, GRANT, or GRANT OPTION.
