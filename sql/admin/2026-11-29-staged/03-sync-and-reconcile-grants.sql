-- Stage 3: split archive-sync, v2 writer, and read-only reconcile grants.
-- Proposal only. Run after PR #106 shared tables and PR #107 v2 tables/routine
-- have been installed and validated on an isolated MariaDB clone.
-- Replace host/secret placeholders privately. No account receives GRANT OPTION.
CREATE USER 'loucka_archive_source_ro'@'<sync-source-host>' IDENTIFIED BY '<set-out-of-band>';
CREATE USER 'loucka_archive_writer'@'<sync-target-host>' IDENTIFIED BY '<set-out-of-band>';
CREATE USER 'loucka_archive_v2_writer'@'<sync-target-host>' IDENTIFIED BY '<set-out-of-band>';
CREATE USER 'loucka_archive_reconcile_source_ro'@'<reconcile-source-host>' IDENTIFIED BY '<set-out-of-band>';
CREATE USER 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>' IDENTIFIED BY '<set-out-of-band>';

-- Source reader shared by v1/v2, plus the reconcile process's separate source
-- connection. Neither target account can write to the source schema.
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_archive_source_ro'@'<sync-source-host>';
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO 'loucka_archive_reconcile_source_ro'@'<reconcile-source-host>';

-- v1 writer: the definer procedure is the only archive write path.
GRANT SELECT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_frozen_archive` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_cursor` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT UPDATE (`watermark`,`last_batch_id`,`updated_utc`) ON `loucka_reconstruction`.`archive_sync_cursor` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_audit` TO 'loucka_archive_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_verification` TO 'loucka_archive_writer'@'<sync-target-host>';

-- v2 writer: direct archive INSERT is explicitly absent; insert through the
-- protected fence-checking SQL SECURITY DEFINER procedure only.
GRANT SELECT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_split_v2` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_cursor` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT UPDATE (`watermark`,`last_cycle_id`,`pending_start`,`pending_end`,`updated_utc`) ON `loucka_reconstruction`.`archive_sync_split_v2_cursor` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_history_cursor` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT UPDATE (`pass_id`,`window_start`,`window_end`,`captured_upper`,`completed_pass_id`,`completed_pass_utc`,`last_cycle_id`,`updated_utc`) ON `loucka_reconstruction`.`archive_sync_split_v2_history_cursor` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_audit` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_verification` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_conflict_ledger` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT INSERT (`sync_name`,`conflict_key`,`dateTime`,`reason_code`,`source_row_sha256`,`target_row_sha256`,`last_seen_cycle_id`,`source_row_json`,`target_row_json`,`first_seen_utc`,`last_seen_utc`,`observations`) ON `loucka_reconstruction`.`archive_sync_split_v2_conflict_ledger` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT UPDATE (`last_seen_utc`,`last_seen_cycle_id`,`observations`) ON `loucka_reconstruction`.`archive_sync_split_v2_conflict_ledger` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_split_v2_cycle` TO 'loucka_archive_v2_writer'@'<sync-target-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_split_v2_cycle_conflict` TO 'loucka_archive_v2_writer'@'<sync-target-host>';

-- Read-only reconciler uses a separate source connection and target connection.
GRANT SELECT ON `loucka_reconstruction`.`archive` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_cursor` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_audit` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_verification` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_cursor` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_history_cursor` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_conflict_ledger` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_cycle` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive_sync_split_v2_cycle_conflict` TO 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';

-- Private DBA validation must confirm these exact users have no inherited or
-- global writes/GRANT OPTION, and that the v1/v2 writer has no direct INSERT on
-- archive. The reconcile user must be denied all writes.
-- SHOW GRANTS FOR 'loucka_archive_source_ro'@'<sync-source-host>';
-- SHOW GRANTS FOR 'loucka_archive_writer'@'<sync-target-host>';
-- SHOW GRANTS FOR 'loucka_archive_v2_writer'@'<sync-target-host>';
-- SHOW GRANTS FOR 'loucka_archive_reconcile_source_ro'@'<reconcile-source-host>';
-- SHOW GRANTS FOR 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';

-- Roll back only newly created identities/grants after stopping both writers;
-- preserve all evidence and archive rows. Remove v2 procedure/tables only via
-- the reviewed PR #107 rollback procedure.
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_archive_source_ro'@'<sync-source-host>';
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_archive_writer'@'<sync-target-host>';
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_archive_v2_writer'@'<sync-target-host>';
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_archive_reconcile_source_ro'@'<reconcile-source-host>';
-- REVOKE ALL PRIVILEGES, GRANT OPTION FROM 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
-- DROP USER 'loucka_archive_source_ro'@'<sync-source-host>';
-- DROP USER 'loucka_archive_writer'@'<sync-target-host>';
-- DROP USER 'loucka_archive_v2_writer'@'<sync-target-host>';
-- DROP USER 'loucka_archive_reconcile_source_ro'@'<reconcile-source-host>';
-- DROP USER 'loucka_archive_reconcile_target_ro'@'<reconcile-target-host>';
