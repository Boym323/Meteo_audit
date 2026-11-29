import json
import unittest
from pathlib import Path

from meteo_audit.provenance_counts import build_provenance_counts


ROOT = Path(__file__).resolve().parents[1]


class SnapshotProvenanceCountTests(unittest.TestCase):
    def test_current_snapshot_counts_are_derived_and_match_known_baseline(self):
        output = ROOT / "PROVENANCE_COUNTS_CORRECTED.json"
        counts = build_provenance_counts(ROOT / "data/historical_value_concordance.sqlite", output)
        self.assertEqual(counts["known_snapshot_comparison"]["matches_existing_counts"], True)
        self.assertEqual(counts["snapshot_rows"] * counts["field_count"], counts["field_value_total"])
        self.assertEqual(sum(counts["nonempty_value_provenance"].values()), counts["nonempty_total"])
        self.assertEqual(counts["nonempty_total"] + counts["missing_values"]["NULL_TOTAL"], counts["field_value_total"])
        self.assertEqual(
            counts["missing_values"]["NULL_WITH_SOURCE_VALUE"]
            + counts["missing_values"]["NULL_WITHOUT_SOURCE_VALUE"],
            counts["missing_values"]["NULL_TOTAL"],
        )
        self.assertEqual(counts["source_snapshot_sha256"], json.loads(output.read_text())["source_snapshot_sha256"])
        self.assertEqual(counts["source_snapshot_sha256"], "1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba")


if __name__ == "__main__":
    unittest.main()

# The large evidence SQLite is archived separately and never stored in Git.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ["data/historical_value_concordance.sqlite"])
