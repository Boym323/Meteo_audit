import hashlib,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class WindReferenceValidationTests(unittest.TestCase):
    def test_all_priority_wind_candidates_have_exact_utc_station_evidence(self):
        d=json.loads((ROOT/'MONTHLY_WIND_REFERENCE_VALIDATION.json').read_text())
        self.assertEqual(d['candidate_counts'],{'windSpeed':31,'windGust':31,'windDir':19})
        self.assertEqual(d['candidate_count'],81)
        self.assertEqual(len(d['station_month_results']),162)
        for row in d['station_month_results']:
            with self.subTest(period=row['period'],variable=row['variable'],station=row['station_id']):
                self.assertIn(row['station_id'],{'0-203-0-11777','0-203-0-11778'})
                self.assertGreater(row['matched_pairs'],2000)
                self.assertLessEqual(row['matched_coverage_of_valid_reference'],1)
                self.assertGreaterEqual(row['matched_coverage_of_valid_reference'],.98)
                self.assertLessEqual(row['reference_slot_coverage_of_expected'],1)
                self.assertEqual(row['valid_reference_slots_in_month'],sum(row['quality_counts'].get(q,0) for q in ('0','0.0')))
                self.assertTrue(row['reference_files_used'])
        self.assertEqual(d['reference_manifest_sha256'],hashlib.sha256((ROOT/'data/chmi-priority-temperature/manifest.json').read_bytes()).hexdigest())
        self.assertLess(min(r['reference_slot_coverage_of_expected'] for r in d['station_month_results']),.70)

    def test_direction_is_circular_and_non_clearance_is_explicit(self):
        d=json.loads((ROOT/'MONTHLY_WIND_REFERENCE_VALIDATION.json').read_text())
        rows=[r for r in d['station_month_results'] if r['variable']=='windDir']
        self.assertEqual(len(rows),38)
        self.assertTrue(all(r['circular_direction_statistics']['circular_mae_deg'] is not None for r in rows))
        self.assertTrue(any('not calibration' in x.lower() for x in d['method_limits']))
        report=(ROOT/'WIND_MONTHLY_VALIDATION_REPORT.md').read_text().lower()
        self.assertIn('okno lokální',report)
        self.assertIn('žádná korekce',report)

    def test_candidate_evidence_retains_wind_physical_review(self):
        d=json.loads((ROOT/'MONTHLY_VALIDATION_EVIDENCE.json').read_text())
        self.assertEqual(d['wind_reference_validation_sha256'],hashlib.sha256((ROOT/'MONTHLY_WIND_REFERENCE_VALIDATION.json').read_bytes()).hexdigest())
        row=next(r for r in d['records'] if r['variable']=='windSpeed')
        self.assertTrue(row['external_validation'])
        self.assertFalse(row['physical_validation'])
        self.assertIn('equal time support',row['limitations'][0]+' '+str(row['limitations']))

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['MONTHLY_VALIDATION_EVIDENCE.json', 'MONTHLY_WIND_REFERENCE_VALIDATION.json'])
