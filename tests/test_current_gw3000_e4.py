import json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CurrentGW3000E4Tests(unittest.TestCase):
 def test_report_is_bound_to_frozen_archive_export_and_stays_blocked(self):
  d=json.loads((ROOT/'CURRENT_GW3000_E4_VALIDATION.json').read_text())
  self.assertEqual(d['row_count'],4651)
  self.assertEqual(d['cadence_minutes'],[5])
  self.assertEqual(d['usUnits'],[16])
  self.assertEqual(d['decision'],'BLOCKED_E4_CURRENT_GW3000; no totals or rates cleared; no historical correction or write performed')
  self.assertEqual(d['rain_archive_field']['nonzero'],177)
  self.assertEqual(d['rainRate_archive_field']['nonzero'],259)
  self.assertEqual(d['decrease_or_reset_candidate_count'],102)
  self.assertEqual(d['schema'],'loucka-current-gw3000-e4-review-v2')
  self.assertIn('sanitized exact rain-field subset',d['evidence_classification'])
  live=d['live_gateway_evidence']
  self.assertIn('GW3000A_V1.2.5',live['firmware'])
  self.assertEqual(live['rain_configuration']['rainFallPriority'],'1')
  self.assertTrue(any(x['img']=='wh40' and x['idst']=='1' for x in live['rain_capable_sensors']))
  self.assertEqual({x['id']:x['val'] for x in live['live_raw_rain_field_subset']['rain']}['0x0D'],'0.0 mm')
  self.assertTrue(any('historical raw' in x.lower() for x in d['unresolved_requirements']))
if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['CURRENT_GW3000_E4_VALIDATION.json'])
