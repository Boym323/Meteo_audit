import json
import hashlib
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class TemperatureReferenceValidationTests(unittest.TestCase):
    def test_candidate_reference_availability_partitions_all_temp_candidates(self):
        doc=json.loads((ROOT/'TEMPERATURE_REFERENCE_AVAILABILITY.json').read_text())
        self.assertEqual(doc['candidate_count'],54)
        self.assertEqual(sum(doc['summary'].values()),54)
        self.assertEqual(doc['summary']['SAME_MONTH_SUBDAILY_AVAILABLE'],31)
        self.assertEqual(doc['summary']['DAILY_CONTEXT_ONLY'],2)
        self.assertEqual(doc['summary']['NO_LOCAL_SAME_MONTH_REFERENCE'],21)

    def test_frozen_chmi_candidate_reference_cache_manifest(self):
        manifest=json.loads((ROOT/'data/chmi-2026-recent/manifest.json').read_text())
        self.assertEqual(len(manifest['files']),4)
        for item in manifest['files']:
            path=ROOT/item['path']
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),item['sha256'])
            self.assertIn(item['period'],{'2026-01','2026-02'})

    def test_evidence_registry_is_bound_to_reference_inputs(self):
        doc=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        for field,path in [('temperature_reference_validation_sha256','MONTHLY_TEMPERATURE_REFERENCE_VALIDATION.json'),('pilot_external_validation_sha256','PILOT_2026_01_EXTERNAL_VALIDATION.json'),('pilot_statistics_sha256','PILOT_2026_01_VALIDATED_STATISTICS.json')]:
            self.assertEqual(doc[field],hashlib.sha256((ROOT/path).read_bytes()).hexdigest())

    def test_regional_chmi_comparison_is_not_mislabeled_as_missing(self):
        doc=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        feb=[r for r in doc['records'] if r['period']=='2026-02' and r['variable']=='outTemp']
        self.assertEqual(len(feb),1)
        self.assertTrue(feb[0]['external_validation'])
        self.assertEqual(feb[0]['evidence_status'],'REGIONAL_REFERENCE_COMPARISON_AVAILABLE_PHYSICAL_VALIDATION_MISSING')
        self.assertEqual(len(feb[0]['reference_summary']),2)
        self.assertFalse(feb[0]['physical_validation'])

    def test_historical_station_month_results_are_quality_filtered_and_aligned(self):
        doc=json.loads((ROOT/'MONTHLY_TEMPERATURE_REFERENCE_VALIDATION.json').read_text())
        self.assertEqual(doc['candidate_month_count'],31)
        availability=json.loads((ROOT/'TEMPERATURE_REFERENCE_AVAILABILITY.json').read_text())
        expected=sum(sum(r.get('cadence')=='10-minute' for r in c['references']) for c in availability['candidates'] if c['reference_status']=='SAME_MONTH_SUBDAILY_AVAILABLE')
        self.assertEqual(len(doc['station_month_results']),expected)
        for row in doc['station_month_results']:
            with self.subTest(period=row['period'],station=row['station_id']):
                self.assertIn(row['station_id'],{'0-203-0-11777','0-203-0-11778'})
                self.assertIn('exact UTC',row['cadence'])
                self.assertEqual(row['valid_reference_slots_in_month'],int(row['quality_counts'].get('0',0))+int(row['quality_counts'].get('0.0',0)))
                self.assertGreater(row['matched_pairs'],0)
                self.assertGreater(row['valid_reference_slots_in_month'],100)
                self.assertGreater(row['expected_10_minute_slots_in_local_civil_month'],100)
                self.assertLessEqual(row['matched_pairs'],row['valid_reference_slots_in_month'])
                self.assertEqual(row['paired_difference_sample_count'],row['matched_pairs'])
                self.assertGreaterEqual(row['matched_coverage_of_valid_reference'],.98)
                self.assertLessEqual(row['matched_coverage_of_valid_reference'],1)
                self.assertTrue(any(k in {'0','0.0'} and v>0 for k,v in row['quality_counts_all_loaded_files'].items()))

    def test_2026_february_uses_adjacent_utc_month_files_and_boundary_coverage(self):
        doc=json.loads((ROOT/'MONTHLY_TEMPERATURE_REFERENCE_VALIDATION.json').read_text())
        rows=[r for r in doc['station_month_results'] if r['period']=='2026-02']
        self.assertEqual(len(rows),2)
        for row in rows:
            self.assertEqual(row['expected_10_minute_slots_in_local_civil_month'],4032)
            self.assertGreaterEqual(row['matched_pairs'],3900)
            self.assertEqual(len(row['reference_files_used']),2)
            self.assertIn('202601',row['reference_files_used'][0]['path']+row['reference_files_used'][1]['path'])
            self.assertIn('202602',row['reference_files_used'][0]['path']+row['reference_files_used'][1]['path'])

    def test_january_pilot_remains_separate_regional_comparator(self):
        doc=json.loads((ROOT/'PILOT_2026_01_EXTERNAL_VALIDATION.json').read_text())
        row=doc['variables']['outTemp']
        self.assertEqual(row['matched_10_min_pairs'],4457)
        self.assertGreater(row['correlation'],.9)
        self.assertIn('identity',row['interpretation'])

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['MONTHLY_TEMPERATURE_REFERENCE_VALIDATION.json', 'MONTHLY_VALIDATION_EVIDENCE.json', 'PILOT_2026_01_EXTERNAL_VALIDATION.json', 'TEMPERATURE_REFERENCE_AVAILABILITY.json', 'data/chmi-2026-recent/manifest.json'])
