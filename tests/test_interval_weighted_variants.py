import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


class IntervalWeightedVariantsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((DATA / "INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_MANIFEST.json").read_text())
        with (DATA / "INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_MONTHLY.csv").open(newline="", encoding="utf-8") as f:
            cls.monthly = list(csv.DictReader(f))
        with (DATA / "INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_ANNUAL.csv").open(newline="", encoding="utf-8") as f:
            cls.annual = list(csv.DictReader(f))

    def test_all_calendar_periods_and_variants_are_materialized(self):
        self.assertEqual(self.manifest["source_rows_read"], 1_695_104)
        self.assertEqual(self.manifest["period_count"], 213)
        self.assertEqual(len(self.monthly), 213 * 8 * 5)
        self.assertEqual(len(self.annual), 18 * 8 * 5)
        self.assertFalse(self.manifest["publication_authorized"])
        self.assertFalse(self.manifest["canonical_variants_replaced"])

    def test_time_coverage_is_bounded_and_rain_is_excluded(self):
        self.assertTrue(all(0 <= float(r["time_coverage"]) <= 1 for r in self.monthly))
        self.assertTrue(all(0 <= float(r["time_coverage"]) <= 1 for r in self.annual))
        self.assertTrue(all(r["variable"] not in {"rain", "rainRate"} for r in self.monthly + self.annual))
        self.assertTrue(all(int(r["overlap_excluded_intervals"]) >= 0 for r in self.monthly + self.annual))

    def test_annual_interval_coverage_equals_monthly_partition(self):
        by_year = {}
        for r in self.monthly:
            key = (r["period"][:4], r["variable"], r["variant"])
            by_year.setdefault(key, []).append(r)
        annual = {(r["period"], r["variable"], r["variant"]): r for r in self.annual}
        for key, months in by_year.items():
            row = annual[key]
            covered = sum(int(m["weight_seconds"]) for m in months)
            period = sum(int(m["period_seconds"]) for m in months)
            self.assertEqual(int(row["weight_seconds"]), covered)
            self.assertEqual(int(row["period_seconds"]), period)
            self.assertAlmostEqual(float(row["time_coverage"]), covered / period if period else 0)


if __name__ == "__main__":
    unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['data/INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_MANIFEST.json'])
