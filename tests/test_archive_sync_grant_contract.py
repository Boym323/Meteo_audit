"""Keep the unified DBA grant stage aligned with v1/v2 protection rules."""
from pathlib import Path
import unittest


GRANT_FILE = (Path(__file__).resolve().parents[1]
              / "sql/admin/2026-11-29-staged/03-sync-and-reconcile-grants.sql")
AUDIT_GRANT_FILE = (Path(__file__).resolve().parents[1]
                    / "sql/admin/2026-11-29-staged/04-audit-import-grants.sql")


class ArchiveSyncGrantContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grants = [line.strip().upper() for line in GRANT_FILE.read_text().splitlines()
                      if line.lstrip().upper().startswith("GRANT ")]

    def grants_for(self, account: str):
        return [line for line in self.grants if f"'{account.upper()}'@" in line]

    def test_v1_and_v2_writers_have_only_protected_archive_insert_paths(self):
        for account, procedure in (
            ("loucka_archive_writer", "GW3000_INSERT_FROZEN_ARCHIVE"),
            ("loucka_archive_v2_writer", "GW3000_INSERT_SPLIT_V2"),
        ):
            grants = self.grants_for(account)
            self.assertTrue(any("GRANT EXECUTE ON PROCEDURE" in g and procedure in g for g in grants))
            self.assertFalse(any("GRANT INSERT" in g and ".`ARCHIVE`" in g for g in grants), grants)
            self.assertFalse(any("GRANT UPDATE" in g and ".`ARCHIVE`" in g for g in grants), grants)

    def test_reconciler_has_select_only_on_all_v2_evidence_tables(self):
        grants = self.grants_for("loucka_archive_reconcile_target_ro")
        tables = {
            "ARCHIVE_SYNC_SPLIT_V2_CURSOR",
            "ARCHIVE_SYNC_SPLIT_V2_HISTORY_CURSOR",
            "ARCHIVE_SYNC_SPLIT_V2_CONFLICT_LEDGER",
            "ARCHIVE_SYNC_SPLIT_V2_CYCLE",
            "ARCHIVE_SYNC_SPLIT_V2_CYCLE_CONFLICT",
        }
        for table in tables:
            self.assertTrue(any("GRANT SELECT ON" in g and f".`{table}`" in g for g in grants), table)
        self.assertFalse(any(not g.startswith("GRANT SELECT ") for g in grants), grants)

    def test_reconcile_source_and_target_accounts_are_separately_scoped(self):
        source = self.grants_for("loucka_archive_reconcile_source_ro")
        target = self.grants_for("loucka_archive_reconcile_target_ro")
        self.assertEqual(len(source), 1)
        self.assertIn("`POCASI-LOUCKA.EU`.`ARCHIVE`", source[0])
        self.assertFalse(any("POCASI-LOUCKA.EU" in g for g in target))

    def test_runtime_grant_stage_never_grants_grant_option_or_direct_archive_insert(self):
        self.assertFalse(any("GRANT OPTION" in g for g in self.grants))
        self.assertFalse(any("GRANT INSERT" in g and ".`ARCHIVE`" in g for g in self.grants))


class AuditAccountGrantContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grants = [line.strip().upper() for line in AUDIT_GRANT_FILE.read_text().splitlines()
                      if line.lstrip().upper().startswith("GRANT ")]

    def grants_for(self, account: str):
        return [line for line in self.grants if f"'{account.upper()}'@" in line]

    def test_audit_source_identity_is_select_only_on_named_schemas(self):
        grants = self.grants_for("loucka_audit_source_ro")
        scopes = {
            "`POCASI-LOUCKA.EU`.*",
            "`POCASI-LOUCKA.EU_GW1000`.*",
            "`POCASI-LOUCKA.EU_OLD`.*",
            "`OLD_WEEWX`.*",
            "`WEEWX_WH1080`.*",
            "`LOUCKA_RECONSTRUCTION`.*",
        }
        self.assertEqual(len(grants), len(scopes))
        self.assertTrue(all(g.startswith("GRANT SELECT ON ") for g in grants), grants)
        self.assertEqual({g.split(" ON ", 1)[1].split(" TO ", 1)[0] for g in grants}, scopes)

    def test_importer_writes_only_audit_tables_and_registry_progress(self):
        grants = self.grants_for("loucka_audit_import")
        self.assertFalse(any("GRANT OPTION" in g for g in grants))
        self.assertFalse(any("ARCHIVE`" in g and any(op in g for op in ("INSERT", "UPDATE", "DELETE"))
                             for g in grants), grants)
        updates = [g for g in grants if g.startswith("GRANT UPDATE")]
        self.assertEqual(len(updates), 1)
        self.assertIn("AUDIT_IMPORT_SOURCE", updates[0])
        for table in ("AUDIT_MIGRATION_OPERATION", "AUDIT_CONCORDANCE_EVIDENCE",
                      "AUDIT_READINESS_RESULT"):
            self.assertTrue(any("GRANT SELECT, INSERT ON" in g and table in g for g in grants), table)


if __name__ == "__main__":
    unittest.main()
