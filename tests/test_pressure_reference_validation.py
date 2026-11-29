import hashlib,json,unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class PressureReferenceValidationTests(unittest.TestCase):
    def test_official_chmi_cache_integrity_and_metadata(self):
        doc=json.loads((ROOT/'data/chmi-2026-synop-pressure/manifest.json').read_text())
        self.assertEqual(len(doc['files']),2)
        self.assertEqual(doc['station_id'] if 'station_id' in doc else doc['files'][0]['station_id'],'0-20000-0-11774')
        self.assertEqual(doc['files'][0]['station']['name'],'Holešov')
        self.assertEqual(doc['files'][0]['station']['elevation_m'],222.25)
        for r in doc['files']:
            self.assertEqual(hashlib.sha256((ROOT/r['path']).read_bytes()).hexdigest(),r['sha256'])
            self.assertEqual(r['element'],'P_hm')
            self.assertTrue(r['url'].startswith('https://opendata.chmi.cz/'))

    def test_pressure_validation_uses_quality_zero_exact_hour_pairs(self):
        doc=json.loads((ROOT/'MONTHLY_PRESSURE_REFERENCE_VALIDATION.json').read_text())
        self.assertEqual(len(doc['station_month_results']),2)
        for row in doc['station_month_results']:
            with self.subTest(period=row['period']):
                self.assertEqual(row['station_id'],'0-20000-0-11774')
                self.assertEqual(row['expected_hourly_utc_slots_in_local_civil_month'],744 if row['period']=='2026-01' else 672)
                self.assertLessEqual(row['valid_p_hm_slots'],row['expected_hourly_utc_slots_in_local_civil_month'])
                metric=row['timestamp_coincident_field_metrics_vs_chmi_p_hm']['barometer']
                self.assertGreaterEqual(metric['matched_coverage_of_valid_reference'],.98)
                self.assertLessEqual(metric['paired_timestamp_count'],row['valid_p_hm_slots'])
                self.assertIn('do not establish equal measurement functions',row['time_method'])
        self.assertEqual(doc['station_month_results'][0]['quality_counts_in_period'].get('3.0'),8)

    def test_candidate_evidence_attaches_pressure_context_without_physical_clearance(self):
        doc=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        self.assertEqual(doc['pressure_reference_validation_sha256'],hashlib.sha256((ROOT/'MONTHLY_PRESSURE_REFERENCE_VALIDATION.json').read_bytes()).hexdigest())
        row=next(r for r in doc['records'] if r['period']=='2026-01' and r['variable']=='barometer')
        self.assertTrue(row['external_validation'])
        self.assertFalse(row['physical_validation'])
        self.assertEqual(row['evidence_status'],'REGIONAL_REFERENCE_COMPARISON_AVAILABLE_PHYSICAL_VALIDATION_MISSING')
        self.assertEqual(row['regional_reference_summary'][0]['station_id'],'0-20000-0-11774')
        self.assertIn('semantics',row['limitations'][-1])

    def test_reference_station_catalog_and_report_describe_the_comparator_limits(self):
        catalog=json.loads((ROOT/'REFERENCE_STATION_CATALOG.json').read_text())
        station=next(r for r in catalog['stations'] if r['station_id']=='0-20000-0-11774')
        self.assertEqual(station['name'],'Holešov')
        self.assertEqual(station['elevation_m'],222.25)
        self.assertIn('P_hm',station['cached_variables'])
        report=(ROOT/'PRESSURE_SEMANTICS_VALIDATION_REPORT.md').read_text()
        self.assertIn('does not prove that is what the Loučka fields mean',report)
        self.assertIn('2026-02',report)

    def test_daily_pressure_context_covers_66_months_without_clearing_any_statistic(self):
        context=json.loads((ROOT/'PRESSURE_DAILY_REFERENCE_CONTEXT.json').read_text())
        self.assertEqual(context['candidate_period_count'],68)
        self.assertEqual(context['candidate_periods_with_quality_zero_daily_avg'],66)
        self.assertEqual(context['candidate_periods_without_daily_avg'],['2026-01','2026-02'])
        self.assertEqual(context['station']['station_id'],'0-20000-0-11774')
        evidence=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        rows=[r for r in evidence['records'] if r['variable']=='barometer']
        self.assertEqual(len(rows),68)
        self.assertEqual(sum(bool(r['pressure_daily_regional_context_summary']) for r in rows),66)
        for row in rows:
            self.assertFalse(row['physical_validation'])
            if row['pressure_daily_regional_context_summary']:
                self.assertFalse(row['external_validation'])
                detail=row['pressure_daily_regional_context_summary']
                self.assertEqual(detail['element'],'P')
                self.assertEqual(detail['timefunc'],'AVG')
                self.assertEqual(set(detail['local_variant_b_month_means_hpa']),{'pressure','barometer','altimeter'})
        self.assertEqual(evidence['daily_pressure_context_sha256'],hashlib.sha256((ROOT/'PRESSURE_DAILY_REFERENCE_CONTEXT.json').read_bytes()).hexdigest())

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['MONTHLY_PRESSURE_REFERENCE_VALIDATION.json', 'MONTHLY_VALIDATION_EVIDENCE.json', 'PRESSURE_DAILY_REFERENCE_CONTEXT.json', 'REFERENCE_STATION_CATALOG.json', 'data/chmi-2026-synop-pressure/manifest.json'])
