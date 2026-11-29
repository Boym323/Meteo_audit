import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class AutomatedCandidateOutcomesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outcomes = json.loads((ROOT / "MASTER_GOAL_AUTOMATED_VALIDATION_CANDIDATE_OUTCOMES.json").read_text())
        cls.candidates = json.loads((ROOT / "MONTHLY_PUBLICATION_CANDIDATES.json").read_text())["candidates"]

    def test_counts_cover_exactly_the_priority_candidates(self):
        self.assertEqual(self.outcomes["candidate_count"], len(self.candidates))
        by_variable = self.outcomes["decision_counts_by_variable"]
        self.assertEqual(sum(sum(counts.values()) for counts in by_variable.values()), len(self.candidates))
        by_year_variable = self.outcomes["decision_counts_by_year_variable"]
        self.assertEqual(sum(sum(sum(counts.values()) for counts in year.values()) for year in by_year_variable.values()), len(self.candidates))

    def test_reviews_are_not_reported_as_rejections_or_publication_authority(self):
        counts = self.outcomes["recommendations"]
        self.assertEqual(counts["READY_FOR_PUBLICATION"], 0)
        self.assertEqual(counts["READY_WITH_DISCLOSED_LIMITATIONS"], 1)
        self.assertEqual(counts["awaiting_physical_or_sensor_validation"], 245)
        self.assertEqual(counts["awaiting_conflict_resolution"], 0)
        self.assertEqual(counts["other_review_states"], 2)
        self.assertEqual(counts["explicitly_rejected"], 0)

    def test_specialist_analysis_is_distinguished_from_sensor_accuracy(self):
        coverage = self.outcomes["specialist_analysis_coverage_by_variable"]
        self.assertEqual(coverage["outTemp"]["candidate_specific_expert_reviews"], 54)
        self.assertEqual(coverage["outTemp"]["subdaily_reference_months"] + coverage["outTemp"]["daily_context_only_months"], 54)
        self.assertTrue(all(row["sensor_accuracy_validated"] == 0 for row in coverage.values()))


if __name__ == "__main__":
    unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['MASTER_GOAL_AUTOMATED_VALIDATION_CANDIDATE_OUTCOMES.json'])
