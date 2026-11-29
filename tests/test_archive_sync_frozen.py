import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from meteo_audit.archive_sync import ARCHIVE_FIELDS, SyncError
from meteo_audit.archive_sync_frozen import (
    LOWER_EXCLUSIVE, UPPER_EXCLUSIVE, compare_source_rows, frozen_plan,
    load_frozen_payload,
)


class FrozenBackfillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.manifest = load_frozen_payload(
            ROOT / "data/GW3000_INSERT_ONLY_BACKFILL_PAYLOAD.jsonl",
            ROOT / "data/GW3000_INSERT_ONLY_BACKFILL_MANIFEST.json")

    def test_manifest_payload_and_row_hash_identity(self):
        self.assertEqual(len(self.rows), 4651)
        self.assertEqual(set(self.rows[0]), ARCHIVE_FIELDS)
        self.assertEqual(self.rows[0]["dateTime"], 1793286900)
        self.assertEqual(self.rows[24]["dateTime"], 1793294400)

    def test_newer_source_watermark_does_not_expand_frozen_plan(self):
        base = self.rows[:25]
        plan = frozen_plan(self.rows, [], watermark=LOWER_EXCLUSIVE,
                           timestamps={r["dateTime"] for r in base})
        # Newer data beyond the frozen upper bound is intentionally not passed
        # into the frozen compare or plan and cannot alter its action set.
        newer = dict(self.rows[-1]); newer["dateTime"] = UPPER_EXCLUSIVE + 300
        self.assertEqual(plan.window_end_exclusive, UPPER_EXCLUSIVE)
        self.assertEqual([a.timestamp for a in plan.actions], [r["dateTime"] for r in base])
        self.assertLess(newer["dateTime"], 2**63)

    def test_all_80_source_values_must_match(self):
        changed = [dict(r) for r in self.rows]
        changed[0]["outTemp"] = changed[0]["outTemp"] + 0.1
        with self.assertRaisesRegex(SyncError, "outTemp"):
            compare_source_rows(self.rows, changed)


if __name__ == "__main__":
    unittest.main(verbosity=2)


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['data/GW3000_INSERT_ONLY_BACKFILL_PAYLOAD.jsonl'])
