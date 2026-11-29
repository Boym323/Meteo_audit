-- PROPOSAL ONLY. Replace both placeholders with the approved dedicated account
-- and exact host before use. Do not assign global privileges or role grants.
GRANT SELECT ON `pocasi-loucka.eu`.`archive` TO '<sync_user>'@'<exact-host>';
GRANT SELECT ON `loucka_reconstruction`.`archive` TO '<sync_user>'@'<exact-host>';
GRANT SELECT, UPDATE ON `loucka_reconstruction`.`archive_sync_cursor` TO '<sync_user>'@'<exact-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_audit` TO '<sync_user>'@'<exact-host>';
GRANT SELECT, INSERT ON `loucka_reconstruction`.`archive_sync_verification` TO '<sync_user>'@'<exact-host>';
GRANT EXECUTE ON PROCEDURE `loucka_reconstruction`.`gw3000_insert_frozen_archive` TO '<sync_user>'@'<exact-host>';

-- Intentionally absent: INSERT/UPDATE/DELETE on archive; any DDL; writes to
-- source; allowlist mutation; routine CREATE/ALTER/DROP.
-- After grant setup, verify SHOW GRANTS for the identity and confirm it has
-- no global privileges, active role grants, or direct archive write privileges.
-- Reapply the routine EXECUTE grant if the procedure is replaced later.
