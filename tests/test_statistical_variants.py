import hashlib
import json
import csv
import sqlite3
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class StatisticalVariantSnapshotTests(unittest.TestCase):
    def test_variant_outputs_are_bound_to_concordance_snapshot(self):
        manifest = json.loads((ROOT / "data/STATISTICAL_VARIANTS_MANIFEST.json").read_text())
        digest = hashlib.sha256((ROOT / "data/historical_value_concordance.sqlite").read_bytes()).hexdigest()
        self.assertEqual(manifest["concordance_sqlite_sha256"], digest)
        self.assertEqual(manifest["source_row_count"], manifest["source_metadata_row_count"])
        with (ROOT / "data/STATISTICAL_VARIANTS_MONTHLY.csv").open(newline="") as stream:
            months = {row["period"] for row in csv.DictReader(stream)}
        with (ROOT / "data/STATISTICAL_VARIANTS_ANNUAL.csv").open(newline="") as stream:
            years = {row["period"] for row in csv.DictReader(stream)}
        connection = sqlite3.connect(f"file:{ROOT / 'data/historical_value_concordance.sqlite'}?mode=ro", uri=True)
        metadata = dict(connection.execute("SELECT key,value FROM snapshot_meta"))
        connection.close()
        fields = len(json.loads(metadata["fields"]))
        variants = len(manifest["variant_definitions"])
        self.assertEqual(manifest["monthly_rows"], len(months) * fields * variants)
        self.assertEqual(manifest["annual_rows"], len(years) * fields * variants)
        self.assertFalse(manifest["publication_authorized"])

    def test_readiness_snapshot_mismatch_is_explicit(self):
        manifest = json.loads((ROOT / "data/STATISTICAL_VARIANTS_MANIFEST.json").read_text())
        alignment = manifest["readiness_snapshot_alignment"]
        self.assertIn(alignment["status"], {"MATCH", "DIFFERENT_SNAPSHOT"})
        if alignment["status"] == "DIFFERENT_SNAPSHOT":
            self.assertNotEqual(alignment["readiness_rows"], alignment["variant_snapshot_rows"])
            self.assertGreaterEqual(alignment["variant_snapshot_rows"], alignment["readiness_rows"])

    def test_wind_direction_uses_speed_from_the_same_variant(self):
        manifest = json.loads((ROOT / "data/STATISTICAL_VARIANTS_MANIFEST.json").read_text())
        self.assertIn("same-row windSpeed value is also included by that variant", manifest["wind_direction_semantics"])
        with (ROOT / "data/STATISTICAL_VARIANTS_MONTHLY.csv").open(newline="") as stream:
            rows = {(r["period"], r["variable"], r["variant"]): r for r in csv.DictReader(stream)}
        b_nov = rows[("2022-11", "windDir", "B_DOCUMENTED_SOURCE_AND_RECOVERY")]
        e_nov = rows[("2022-11", "windDir", "E_FULL_CURRENT_ARCHIVE")]
        self.assertEqual(b_nov["mean_time_weighted"], "")
        self.assertGreater(int(b_nov["wind_direction_without_variant_speed_excluded"]), 0)
        self.assertNotEqual(e_nov["mean_time_weighted"], "")
        b_dec = rows[("2022-12", "windDir", "B_DOCUMENTED_SOURCE_AND_RECOVERY")]
        e_dec = rows[("2022-12", "windDir", "E_FULL_CURRENT_ARCHIVE")]
        self.assertLess(float(b_dec["coverage"]), float(e_dec["coverage"]))


if __name__ == "__main__":
    unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['data/STATISTICAL_VARIANTS_MANIFEST.json'])
