"""Integrity checks for frozen statistical-readiness deliverables."""
import csv
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class StatisticalReadinessOutputTests(unittest.TestCase):
    def rows(self,name):
        with (ROOT/'data'/name).open(newline='') as f:return list(csv.DictReader(f))

    def test_full_daily_core_coverage_and_unique_keys(self):
        rows=self.rows('DAILY_STATISTICAL_COVERAGE.csv')
        self.assertEqual(len(rows),52088)
        keys={(r['local_day'],r['variable']) for r in rows}
        self.assertEqual(len(keys),len(rows))
        self.assertTrue(all(r['variable'] in {'outTemp','outHumidity','windSpeed','windGust','barometer','windDir','pressure','altimeter'} for r in rows))

    def test_protected_diagnostic_and_partial_periods_are_labeled(self):
        months=self.rows('MONTHLY_STATISTICAL_READINESS.csv')
        self.assertEqual(len(months),1696)
        annual=self.rows('ANNUAL_STATISTICAL_READINESS.csv')
        self.assertTrue(all(r['status']=='PROTECTED_Q1_2018_REVIEW_REQUIRED' for r in months if r['period'] in {'2018-01','2018-02','2018-03'}))
        self.assertTrue(all(r['status']=='DIAGNOSTIC_2021_NO_PRODUCTION_DECISION' for r in months if r['period'].startswith('2021-')))
        self.assertTrue(all(r['status']=='REVIEW_REQUIRED_Q1_2018_PROTECTED_SUBPERIOD' for r in annual if r['period']=='2018'))
        self.assertTrue(all(r['status']=='PARTIAL_CURRENT_MONTH_NOT_CERTIFIABLE' for r in months if r['period']=='2026-10'))
        self.assertTrue(all(r['status']=='PARTIAL_YEAR_NOT_CERTIFIABLE' for r in annual if r['period']=='2026'))
        self.assertTrue(all(r['status']=='PARTIAL_FIRST_OBSERVED_YEAR_NOT_CERTIFIABLE' for r in annual if r['period']=='2009'))


    def test_wind_direction_uses_circular_statistics(self):
        rows=self.rows('DAILY_STATISTICAL_COVERAGE.csv')
        restored=[r for r in rows if r['local_day']=='2019-01-01' and r['variable']=='windDir']
        self.assertEqual(len(restored),1)
        r=restored[0]
        self.assertEqual(r['restored_events'],'1')
        self.assertEqual(r['value_semantics'],'TIME_WEIGHTED_CIRCULAR_DIRECTION_MEAN; MIN/MAX_NOT_APPLICABLE')
        self.assertEqual(r['value_min_current_archive'],'')
        self.assertEqual(r['value_max_current_archive'],'')
        if r['value_mean_current_archive']:
            self.assertGreaterEqual(float(r['value_mean_current_archive']),0)
            self.assertLess(float(r['value_mean_current_archive']),360)
        self.assertGreaterEqual(float(r['direction_resultant_length']),0)
        self.assertLessEqual(float(r['direction_resultant_length']),1)

    def test_estimates_are_disclosed_and_rainfall_excluded(self):
        rows=self.rows('MONTHLY_STATISTICAL_READINESS.csv')
        self.assertTrue(any(int(r['estimated_values_in_archive'])>0 for r in rows))
        self.assertTrue(all(r['value_semantics'] in {'CURRENT_ARCHIVE_RAW; ESTIMATES NOT REMOVED','TIME_WEIGHTED_CIRCULAR_DIRECTION_MEAN; MIN/MAX_NOT_APPLICABLE'} for r in rows))
        self.assertFalse(any(r['variable'] in {'rain','rainRate'} for r in rows))
        api=json.loads((ROOT/'data/STATISTICAL_READINESS_API.json').read_text())
        self.assertEqual(api['snapshot_date'],'2026-11-14')
        self.assertEqual(api['archive_coverage_through_local'],'2026-10-29')
        self.assertEqual(len(api['daily']),len(self.rows('DAILY_STATISTICAL_COVERAGE.csv')))

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['data/DAILY_STATISTICAL_COVERAGE.csv', 'data/MONTHLY_STATISTICAL_READINESS.csv'])
