"""Keep the unified DBA grant stage aligned with v1/v2 protection rules."""
from pathlib import Path
import unittest


GRANT_FILE = (Path(__file__).resolve().parents[1]
              / "sql/admin/2026-11-29-staged/03-sync-and-reconcile-grants.sql")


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


if __name__ == "__main__":
    unittest.main()
