import json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class HistoricalConflictEpochReviewTests(unittest.TestCase):
 def test_review_preserves_totals_and_open_transform_status(self):
  d=json.loads((ROOT/'HISTORICAL_CONFLICT_EPOCH_REVIEW.json').read_text())
  self.assertEqual(d['conflicting_values'],4832556)
  self.assertEqual(d['legacy_disagreement_values']+d['rounding_only_values'],4832556)
  self.assertEqual(d['unmatched_target_values'],3)
  self.assertEqual(d['value_level_transformation_supported'],0)
  self.assertTrue(d['interpretation_limits'])
  self.assertGreater(len(d['epoch_review_rows']),0)
  rows=d['directional_source_distribution_rows']
  self.assertEqual(d['schema'],'loucka-historical-conflict-epoch-review-v2')
  self.assertGreater(len(rows),0)
  self.assertTrue(all(r['sensor_or_driver_epoch_proven'] is False for r in rows))
  self.assertTrue(all(r['pairs_target_matches_primary_and_archives_differ']==sum(r['legacy_minus_primary_sign_counts'].values()) for r in rows))
  self.assertGreater(sum(r['legacy_equals_3_6_times_primary_within_1e-9'] for r in rows if r['variable'] in {'windSpeed','windGust'}),0)
  self.assertEqual(d['value_level_transformation_supported'],0)
  md=(ROOT/'HISTORICAL_CONFLICT_EPOCH_REVIEW.md').read_text()
  self.assertIn('not proven cause',md)
  self.assertIn('2009–2013',md)
  self.assertIn('identical raw speed/gust values',md)
if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['HISTORICAL_CONFLICT_EPOCH_REVIEW.json'])
