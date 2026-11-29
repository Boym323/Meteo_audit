import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).parents[1] / "scripts" / "migration_preflight_guard.py"
spec = importlib.util.spec_from_file_location("migration_preflight_guard", MODULE_PATH)
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def d_operation():
    dt, variable, old, new = 1401297300, "outHumidity", None, 54
    row = {
        "dateTime": str(dt), "variable": variable, "production_value": "null", "reconstruction_value": "54",
        "operation_type": "NULL_FILL", "approval_batch_id": "MIG-D-outHumidity-2014",
        "classification_groups": "B;D", "technical_test_eligibility": "TEST_ELIGIBLE_IF_CLONE_AVAILABLE",
        "risk_category": "E2_NULL_FILL_SOURCE_CLAIM", "production_approval_status": "REQUIRES_SEPARATE_OWNER_APPROVAL",
        "protected_period": "", "expected_old_state": "NULL",
        "expected_old_hash": guard.sha({"dateTime": dt, "variable": variable, "value": guard.scalar(old)}),
        "proposed_value_hash": guard.sha({"dateTime": dt, "variable": variable, "value": guard.scalar(new)}),
        "source_database": "old_weewx", "source_time": str(dt), "source_value": "54",
        "source_value_verification_status": "VERIFIED_DIRECT_SOURCE_ROW", "source_row_units": "17", "source_row_interval": "5",
        "source_row_hash": guard.sha({"dateTime": dt, "usUnits": 17, "interval": 5, "variable": variable, "value": 54}),
        "audit_event_id": "135131", "audit_state_matches_current_reconstruction": "true",
    }
    return row


def row_insert():
    dt = 1401297300
    full = {"dateTime": dt, "usUnits": 17, "interval": 5}
    for i in range(77):
        full[f"field_{i}"] = None
    row_hash = guard.sha({key: guard.scalar(full[key]) for key in sorted(full)})
    return {
        "dateTime": str(dt), "variable": "__ARCHIVE_ROW__", "operation_type": "INSERT",
        "approval_batch_id": "MIG-B-ROW-2014", "classification_groups": "B",
        "technical_test_eligibility": "TEST_ELIGIBLE_IF_CLONE_AVAILABLE", "risk_category": "E2_SOURCE_REVIEWED",
        "production_approval_status": "REQUIRES_SEPARATE_OWNER_APPROVAL", "protected_period": "",
        "expected_old_state": "ROW_ABSENT", "expected_old_hash": guard.sha({"dateTime": dt, "row_state": "ABSENT"}),
        "proposed_value_hash": row_hash, "full_row_hash": row_hash,
        "full_row_json": __import__("json").dumps(full),
    }, full


class PreflightGuardTests(unittest.TestCase):
    def test_accepts_one_verified_null_fill_for_test(self):
        row = d_operation()
        self.assertEqual([], guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"outHumidity"}))

    def test_rejects_protected_timestamp_even_if_manifest_label_is_blank(self):
        row = d_operation()
        row["dateTime"] = str(1514764800)  # 2018-01-01 Europe/Prague
        errors = guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"outHumidity"})
        self.assertTrue(any("protected timestamp" in error for error in errors))

    def test_rejects_e4_even_if_row_claims_test_eligibility(self):
        row = d_operation()
        row["variable"] = "rain"
        row["risk_category"] = "E4"
        row["classification_groups"] = "D;G"
        errors = guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"rain"})
        self.assertTrue(any("E4 rainfall" in error for error in errors))

    def test_rejects_estimates(self):
        row = d_operation()
        row["classification_groups"] = "D;E"
        self.assertTrue(guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"outHumidity"}))

    def test_rejects_unselected_batch(self):
        row = d_operation()
        self.assertTrue(any("not explicitly selected" in error for error in guard.validate_operation_rows([row], set(), {"outHumidity"})))

    def test_rejects_duplicate_targets(self):
        row = d_operation()
        errors = guard.validate_operation_rows([row, row.copy()], {row["approval_batch_id"]}, {"outHumidity"})
        self.assertTrue(any("duplicate timestamp/variable" in error for error in errors))

    def test_rejects_old_value_hash_tampering(self):
        row = d_operation()
        row["expected_old_hash"] = "0" * 64
        self.assertTrue(any("value hash mismatch" in error for error in guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"outHumidity"})))

    def test_rejects_source_claim_without_reread(self):
        row = d_operation()
        row["source_value_verification_status"] = "NOT_REQUERIED"
        self.assertTrue(any("source archive" in error for error in guard.validate_operation_rows([row], {row["approval_batch_id"]}, {"outHumidity"})))

    def test_insert_requires_exact_80_column_row_and_hash(self):
        row, full = row_insert()
        self.assertFalse(guard.validate_operation_rows([row], {row["approval_batch_id"]}, set(full)))
        row["full_row_json"] = '{"dateTime":1}'
        self.assertTrue(guard.validate_operation_rows([row], {row["approval_batch_id"]}, set(full)))

    def test_source_grants_must_be_read_only(self):
        grants = ["GRANT SELECT ON `pocasi-loucka.eu`.* TO `auditor`@`%`"]
        self.assertEqual([], guard.parse_grants(grants, "test_loucka", source=True))
        self.assertTrue(guard.parse_grants(["GRANT SELECT, UPDATE ON `pocasi-loucka.eu`.* TO `auditor`@`%`"], "test_loucka", source=True))

    def test_target_grants_cannot_include_production_or_global_write(self):
        self.assertTrue(guard.parse_grants(["GRANT SELECT, UPDATE ON `pocasi-loucka.eu`.* TO `test`@`%`"], "test_loucka", source=False))
        self.assertTrue(guard.parse_grants(["GRANT ALL PRIVILEGES ON *.* TO `test`@`%`"], "test_loucka", source=False))

    def test_target_privileges_are_collected_only_for_target_schema(self):
        grants = ["GRANT SELECT, UPDATE ON `test_loucka`.* TO `tester`@`%`", "GRANT SELECT, INSERT ON `pocasi-loucka.eu`.* TO `tester`@`%`"]
        self.assertEqual({"SELECT", "UPDATE"}, guard.scoped_privileges(grants, "test_loucka"))


if __name__ == "__main__":
    unittest.main()
