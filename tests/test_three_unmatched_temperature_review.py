import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class ThreeUnmatchedTemperatureReviewTests(unittest.TestCase):
    def test_each_unmatched_value_has_a_conservative_case_disposition(self):
        doc=json.loads((ROOT/'THREE_UNMATCHED_TEMPERATURE_VALUES_REVIEW.json').read_text())
        self.assertEqual(doc['count'],3)
        self.assertEqual(doc['snapshot_id'],'1e34859d05bb0ec20d3810c4fbb376d231a6ee0bfca0c4c636dcfb2d1114e4ba')
        rows={r['period']:r for r in doc['results']}
        self.assertEqual(set(rows),{'2015-01','2015-02','2022-12'})
        for period,row in rows.items():
            with self.subTest(period=period):
                self.assertFalse(row['correction_authorized'])
                self.assertIsNone(row['replacement_value'])
                self.assertTrue(row['expert_disposition'])
                self.assertEqual(row['quantitative_context']['timestamp_evidence_rows_in_month'],
                                 {'2015-01':8904,'2015-02':8037,'2022-12':8919}[period])
        for period in ('2015-01','2015-02'):
            self.assertTrue(rows[period]['expert_disposition'].startswith('NO_METEOROLOGICAL_CORRECTION'))
            self.assertEqual(rows[period]['quantitative_context']['material_alternative_values_C'],[])
        unresolved=rows['2022-12']
        self.assertTrue(unresolved['expert_disposition'].startswith('UNRESOLVED_SOURCE_CONFLICT'))
        self.assertEqual(unresolved['quantitative_context']['material_alternative_values_C'],['0.525'])
        self.assertAlmostEqual(float(unresolved['quantitative_context']['illustrative_single_slot_month_mean_shift_C']),0.525/8919)
        regional=unresolved['regional_reference_context']
        self.assertEqual(regional['method'].split(';')[0],'Exact UTC timestamps only')
        self.assertEqual(len(regional['stations']),2)
        self.assertTrue(all(s['status']=='AVAILABLE' and s['exact_timestamp_match_count']==0 for s in regional['stations']))
        assessment=unresolved['regional_reference_assessment']
        self.assertEqual(assessment['status'],'ADJACENT_REGIONAL_CONTEXT_ONLY')
        self.assertEqual(len(assessment['nearest_slot_comparisons']),4)
        self.assertTrue(all(x['absolute_difference_from_legacy_C'] < x['absolute_difference_from_target_C']
                            for x in assessment['nearest_slot_comparisons']))
        self.assertFalse(unresolved['correction_authorized'])

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['THREE_UNMATCHED_TEMPERATURE_VALUES_REVIEW.json'])
