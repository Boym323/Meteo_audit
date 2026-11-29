import csv,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class PublicationV3ExportTests(unittest.TestCase):
 def test_exports_have_full_matrix_and_no_authorization(self):
  doc=json.loads((ROOT/'STATISTICAL_PUBLICATION_DECISIONS_V3.json').read_text())
  with (ROOT/'STATISTICAL_PUBLICATION_DECISIONS_V3.csv').open() as f: rows=list(csv.DictReader(f))
  self.assertEqual(doc['schema'],'loucka-publication-decisions-v3')
  self.assertEqual(len(doc['decisions']),3927);self.assertEqual(len(rows),3927)
  self.assertFalse(doc['publication_authorized'])
  self.assertTrue(all(x['publication_authorized'] is False for x in doc['decisions']))
  self.assertEqual(doc['ready_for_publication_rows'],0)
  self.assertEqual(doc['ready_with_disclosed_limitations_rows'],2)
 def test_decision_rows_have_period_bounds_and_explicit_identity(self):
  doc=json.loads((ROOT/'STATISTICAL_PUBLICATION_DECISIONS_V3.json').read_text())
  for row in doc['decisions']:
   self.assertIn('statistic_id',row);self.assertIn('period_start',row);self.assertIn('period_end',row)
   self.assertEqual(row['timezone'],'Europe/Prague')
   if row['scope']=='MONTHLY' and row['variable'] in {'outTemp','outHumidity','barometer','windSpeed','windGust','windDir'} and row['statistic']=='MEAN':
    self.assertIn('individual_evidence_record',row)
 def test_monthly_candidate_readiness_uses_variant_b_and_its_interval_coverage(self):
  with (ROOT/'MONTHLY_PUBLICATION_CANDIDATES.json').open() as f: candidates=json.load(f)['candidates']
  with (ROOT/'data/PUBLICATION_READINESS_DECISIONS.csv').open() as f: decisions=list(csv.DictReader(f))
  with (ROOT/'data/STATISTICAL_VARIANTS_MONTHLY.csv').open() as f:
   slots={(r['period'],r['variable'],r['variant']):r for r in csv.DictReader(f)}
  with (ROOT/'data/INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_MONTHLY.csv').open() as f:
   intervals={(r['period'],r['variable'],r['variant']):r for r in csv.DictReader(f)}
  rows={(r['period'],r['variable'],r['statistic']):r for r in decisions}
  for candidate in candidates:
   key=(candidate['period'],candidate['variable'])
   row=rows[(*key,'MEAN')]
   slot=slots[(*key,'B_DOCUMENTED_SOURCE_AND_RECOVERY')]
   interval=intervals[(*key,'B_DOCUMENTED_SOURCE_AND_RECOVERY')]
   self.assertTrue(row['statistics_used'].startswith('B_DOCUMENTED_SOURCE_AND_RECOVERY'))
   self.assertAlmostEqual(float(row['coverage_used']),float(slot['coverage']))
   self.assertAlmostEqual(float(row['candidate_selection_coverage']),float(candidate['selection_coverage']))
   temporal=json.loads(row['interval_coverage'])
   self.assertEqual(temporal['variant'],'B_DOCUMENTED_SOURCE_AND_RECOVERY')
   self.assertAlmostEqual(temporal['safe_time_coverage'],float(interval['time_coverage']))
  nov=rows[('2022-11','windDir','MEAN')]
  self.assertEqual(float(nov['coverage_used']),0)
  self.assertEqual(float(json.loads(nov['interval_coverage'])['safe_time_coverage']),0)
  self.assertEqual(nov['publication_readiness'],'NOT_REPRESENTATIVE_COVERAGE')
  self.assertIn('same-variant positive windSpeed',nov['uncertainty'])
  dec=rows[('2022-12','windDir','MEAN')]
  self.assertAlmostEqual(float(dec['coverage_used']),0.6841397849462365)
  self.assertAlmostEqual(float(json.loads(dec['interval_coverage'])['safe_time_coverage']),0.6842517921146953)
  self.assertEqual(dec['publication_readiness'],'NOT_REPRESENTATIVE_COVERAGE')
 def test_all_monthly_and_annual_decisions_use_matching_interval_variant(self):
  with (ROOT/'data/PUBLICATION_READINESS_DECISIONS.csv').open() as f: decisions=list(csv.DictReader(f))
  with (ROOT/'data/INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_MONTHLY.csv').open() as f:
   monthly={(r['period'],r['variable'],r['variant']):r for r in csv.DictReader(f)}
  with (ROOT/'data/INTERVAL_WEIGHTED_STATISTICAL_VARIANTS_ANNUAL.csv').open() as f:
   annual={(r['period'],r['variable'],r['variant']):r for r in csv.DictReader(f)}
  with (ROOT/'MONTHLY_PUBLICATION_CANDIDATES.json').open() as f: candidates={(r['period'],r['variable']) for r in json.load(f)['candidates']}
  checked=0
  for row in decisions:
   if row['statistic'] not in {'MEAN','EXTREMA'}: continue
   variant='B_DOCUMENTED_SOURCE_AND_RECOVERY' if row['scope']=='MONTHLY' and row['statistic']=='MEAN' and (row['period'],row['variable']) in candidates else 'E_FULL_CURRENT_ARCHIVE'
   source=monthly if row['scope']=='MONTHLY' else annual
   interval=source[(row['period'],row['variable'],variant)]
   temporal=json.loads(row['interval_coverage'])
   self.assertEqual(temporal['variant'],variant)
   self.assertAlmostEqual(temporal['safe_time_coverage'],float(interval['time_coverage']))
   self.assertLessEqual(temporal['safe_time_coverage'],1.0)
   checked+=1
  self.assertGreater(checked,3000)
  low=next(r for r in decisions if r['scope']=='ANNUAL' and r['period']=='2011' and r['variable']=='outTemp' and r['statistic']=='MEAN')
  self.assertLess(json.loads(low['interval_coverage'])['safe_time_coverage'],0.95)
  self.assertEqual(low['publication_readiness'],'NOT_REPRESENTATIVE_COVERAGE')
 def test_e4_isolation_and_protected_diagnostic_periods(self):
  with (ROOT/'data/PUBLICATION_READINESS_DECISIONS.csv').open() as f: rows=list(csv.DictReader(f))
  e4=[r for r in rows if r['publication_readiness']=='BLOCKED_E4']
  self.assertTrue(e4)
  self.assertTrue(all(r['variable'] in {'rain','rainRate'} for r in e4))
  self.assertEqual({r['variable'] for r in e4},{'rain','rainRate'})
  protected=[r for r in rows if r['scope']=='MONTHLY' and r['period'] in {'2018-01','2018-02','2018-03'}]
  self.assertTrue(protected)
  self.assertTrue(all(r['publication_readiness']=='PROTECTED' for r in protected if r['variable'] not in {'rain','rainRate'}))
  diagnostic=[r for r in rows if r['period'].startswith('2021') and r['variable'] not in {'rain','rainRate'}]
  self.assertTrue(diagnostic)
  self.assertTrue(all(r['publication_readiness']=='DIAGNOSTIC_ONLY' for r in diagnostic))
if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['MONTHLY_PUBLICATION_CANDIDATES.json', 'STATISTICAL_PUBLICATION_DECISIONS_V3.json', 'data/PUBLICATION_READINESS_DECISIONS.csv'])
