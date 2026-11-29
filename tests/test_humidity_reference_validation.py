import hashlib
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class HumidityReferenceValidationTests(unittest.TestCase):
    def test_exact_utc_monthly_chmi_comparisons_and_quality_accounting(self):
        doc=json.loads((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_text())
        self.assertEqual(doc['candidate_period_count'],45)
        self.assertGreaterEqual(len(doc['candidate_periods']),20)
        self.assertEqual(doc['reference_manifest_sha256'],hashlib.sha256((ROOT/'data/chmi-priority-temperature/manifest.json').read_bytes()).hexdigest())
        for row in doc['station_month_results']:
            with self.subTest(period=row['period'],station=row['station_id']):
                self.assertIn(row['station_id'],{'0-203-0-11777','0-203-0-11778'})
                days=row['expected_10_minute_slots_in_local_civil_month']//144
                self.assertGreater(days,27)
                self.assertGreater(row['matched_pairs'],3000)
                self.assertGreaterEqual(row['matched_coverage_of_valid_reference'],.98)
                self.assertLessEqual(row['matched_pairs'],row['valid_reference_slots_in_month'])
                self.assertEqual(row['valid_reference_slots_in_month'],int(row['quality_counts'].get('0',0))+int(row['quality_counts'].get('0.0',0)))
                self.assertGreaterEqual(len(row['reference_files_used']),1)
                self.assertIn('no interpolation',row['cadence'].lower())

    def test_plateau_context_is_regional_and_does_not_clear_sensor_review(self):
        doc=json.loads((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_text())
        self.assertGreaterEqual(len(doc['local_ge99_plateau_runs']['2026-01']),1)
        self.assertGreaterEqual(len(doc['local_ge99_plateau_runs']['2026-02']),1)
        self.assertTrue(any(r['reference_matched_slots']>0 for r in doc['station_month_results'][0]['local_ge99_plateau_runs_with_reference_context']))
        self.assertTrue(any('not calibration' in x.lower() or 'not prove' in x.lower() for x in doc['method_limits']))

    def test_candidate_evidence_links_february_humidity_reference_and_preserves_review(self):
        doc=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        self.assertEqual(doc['humidity_reference_validation_sha256'],hashlib.sha256((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_bytes()).hexdigest())
        row=next(r for r in doc['records'] if r['period']=='2026-02' and r['variable']=='outHumidity')
        self.assertTrue(row['external_validation'])
        self.assertFalse(row['physical_validation'])
        self.assertEqual(row['evidence_status'],'REGIONAL_REFERENCE_COMPARISON_AVAILABLE_PHYSICAL_VALIDATION_MISSING')
        self.assertEqual(len(row['reference_summary']),2)
        self.assertEqual(len(row['regional_reference_summary']),2)
        jan=next(r for r in doc['records'] if r['period']=='2026-01' and r['variable']=='outHumidity')
        self.assertEqual(jan['evidence_status'],'PILOT_EVIDENCE_AVAILABLE')
        self.assertFalse(jan['physical_validation'])
        self.assertEqual(len(jan['regional_reference_summary']),2)

    def test_plateau_meteorology_context_is_exact_time_and_keeps_sensor_blocked(self):
        ref=json.loads((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_text())
        review=json.loads((ROOT/'HUMIDITY_CANDIDATE_VALIDATION_REVIEW.json').read_text())
        self.assertEqual(ref['plateau_weather_summary']['candidate_periods'],45)
        self.assertEqual(ref['plateau_weather_summary']['local_ge_99_plateau_runs'],444)
        jan=ref['plateau_weather_context_by_period']['2026-01']
        self.assertEqual(jan['plateau_run_count'],13)
        self.assertGreater(jan['plateau_temperature_c']['n'],0)
        self.assertGreater(jan['plateau_wind_speed_kmh']['n'],0)
        station=jan['exact_utc_reference_context_during_plateaus']['0-203-0-11777']
        self.assertGreater(station['reference_matched_slots_during_plateaus'],0)
        self.assertLessEqual(station['reference_slots_ge_99_pct'],station['reference_matched_slots_during_plateaus'])
        self.assertIn('Neither identifies cause',ref['plateau_weather_summary']['interpretation_limit'])
        self.assertFalse(review['sensor_accuracy_validated'])
        jan_review=next(r for r in review['records'] if r['period']=='2026-01')
        self.assertEqual(jan_review['disposition'],'REVIEW_REQUIRED_SENSOR_VALIDATION')
        self.assertFalse(jan_review['physical_validation'])
        self.assertEqual(jan_review['plateau_meteorological_context']['plateau_run_count'],13)

    def test_daily_humidity_context_covers_subdaily_gaps_without_clearing_candidates(self):
        context=json.loads((ROOT/'HUMIDITY_DAILY_REFERENCE_CONTEXT.json').read_text())
        ref=json.loads((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_text())
        missing=set(ref['candidate_periods_without_compatible_subdaily_reference'])
        self.assertEqual(len(missing),20)
        for period in missing:
            rows=[r for r in context['results'] if r['period']==period and r['valid_quality_zero_days']>0]
            self.assertTrue(rows,period)
            self.assertTrue(all(r['comparison_status']=='DAILY_CONTEXT_ONLY' for r in rows))
        evidence=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        humidity=[r for r in evidence['records'] if r['variable']=='outHumidity']
        self.assertEqual(len(humidity),45)
        self.assertEqual(sum(bool(r['daily_humidity_regional_context_summary']) for r in humidity),43)
        self.assertTrue(all(not r['physical_validation'] for r in humidity))
        self.assertTrue(all(not r['external_validation'] for r in humidity if r['period'] in missing))
        self.assertEqual(evidence['daily_humidity_context_sha256'],hashlib.sha256((ROOT/'HUMIDITY_DAILY_REFERENCE_CONTEXT.json').read_bytes()).hexdigest())

    def test_all_humidity_candidates_have_individual_conservative_dispositions(self):
        review=json.loads((ROOT/'HUMIDITY_CANDIDATE_VALIDATION_REVIEW.json').read_text())
        self.assertEqual(review['candidate_count'],45)
        self.assertEqual(review['matched_subdaily_candidates'],25)
        self.assertEqual(review['daily_context_only_candidates'],20)
        self.assertEqual(review['without_cached_reference_candidates'],0)
        self.assertFalse(review['publication_authorized'])
        evidence=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        humidity=[r for r in evidence['records'] if r['variable']=='outHumidity']
        self.assertEqual(len(humidity),45)
        for row in humidity:
            disposition=row['humidity_candidate_validation_review']
            self.assertIsNotNone(disposition,row['period'])
            self.assertEqual(disposition['disposition'],'REVIEW_REQUIRED_SENSOR_VALIDATION')
            self.assertFalse(disposition['physical_validation'])
            self.assertFalse(disposition['publication_authorized'])
            self.assertEqual(len(disposition['unresolved_blockers']),3)

    def test_report_has_one_individual_archive_screen_for_all_45_candidates(self):
        candidates=json.loads((ROOT/'MONTHLY_CANDIDATE_SERIES_DIAGNOSTICS.json').read_text())
        periods={r['period'] for r in candidates['records'] if r['variable']=='outHumidity'}
        report=(ROOT/'HUMIDITY_SENSOR_VALIDATION_REPORT.md').read_text()
        self.assertEqual(len(periods),45)
        marker='## Individual archive-series outcome for every priority candidate'
        self.assertIn(marker,report)
        section=report.split(marker,1)[1].split('\n- 2026-01:',1)[0]
        for period in periods:
            with self.subTest(period=period):
                self.assertEqual(section.count(f'| {period} |'),1)
        validation=json.loads((ROOT/'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json').read_text())
        self.assertIn('candidates without compatible same-month 10-minute humidity references',report.lower())
        self.assertEqual(len(validation['candidate_periods_without_compatible_subdaily_reference']),20)

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['HUMIDITY_CANDIDATE_VALIDATION_REVIEW.json', 'HUMIDITY_DAILY_REFERENCE_CONTEXT.json', 'MONTHLY_CANDIDATE_SERIES_DIAGNOSTICS.json', 'MONTHLY_HUMIDITY_REFERENCE_VALIDATION.json', 'MONTHLY_VALIDATION_EVIDENCE.json'])
