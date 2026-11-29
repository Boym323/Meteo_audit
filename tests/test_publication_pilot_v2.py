import importlib.util
import json
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('pilot',ROOT/'scripts/build_publication_pilot_v2.py')
pilot=importlib.util.module_from_spec(spec);spec.loader.exec_module(pilot)
matrix_spec=importlib.util.spec_from_file_location('matrix',ROOT/'scripts/build_publication_readiness_matrix.py')
matrix=importlib.util.module_from_spec(matrix_spec);matrix_spec.loader.exec_module(matrix)

class DecisionPolicyTests(unittest.TestCase):
    def setUp(self):
        self.base={'integrity_ok':True,'estimates':0,'representative':True,'sensor_error':False,
                   'unmatched_conflicts':0,'physical_validation':True,'provenance_sufficient':True,
                   'external_validation':True,'independent_sensor_lineage':True,
                   'documented_archive_continuity':True,'explicit_limitations':True}
    def test_full_evidence_can_be_ready(self):
        self.assertEqual(pilot.classify_decision(self.base)[0],'READY_FOR_PUBLICATION')
    def test_documented_station_history_can_be_limited_ready(self):
        e=dict(self.base,external_validation=False,independent_sensor_lineage=False)
        self.assertEqual(pilot.classify_decision(e)[0],'READY_WITH_DISCLOSED_LIMITATIONS')
    def test_estimate_and_conflict_gates(self):
        self.assertEqual(pilot.classify_decision(dict(self.base,estimates=1))[0],'REVIEW_REQUIRED_ESTIMATES')
        self.assertEqual(pilot.classify_decision(dict(self.base,unmatched_conflicts=1))[0],'REVIEW_REQUIRED_CONFLICTS')
    def test_protected_and_e4_precedence(self):
        self.assertEqual(pilot.classify_decision(dict(self.base,protected=True))[0],'PROTECTED')
        self.assertEqual(pilot.classify_decision(dict(self.base,e4=True))[0],'BLOCKED_E4')
    def test_matrix_positive_branches_are_evidence_gated(self):
        e={'integrity':True,'estimates':0,'representative':True,'known_sensor_fault':False,'unresolved_conflicts':0,'physical_interpretation':True,'value_provenance':True,'external_validation':True,'independent_sensor_lineage':True}
        self.assertEqual(matrix.classify_evidence(e)[0],'READY_FOR_PUBLICATION')
        e.update(external_validation=False,independent_sensor_lineage=False,documented_archive_continuity=True,explicit_limitations=True)
        self.assertEqual(matrix.classify_evidence(e)[0],'READY_WITH_DISCLOSED_LIMITATIONS')

class GeneratedEvidenceTests(unittest.TestCase):
    def test_provenance_counts_partition_nonnull_and_null(self):
        p=json.loads((ROOT/'PROVENANCE_COUNTS_CORRECTED.json').read_text())
        cats=p['nonempty_value_provenance'];missing=p['missing_values']
        self.assertEqual(sum(cats.values()),p['nonempty_total'])
        self.assertEqual(missing['NULL_WITH_SOURCE_VALUE']+missing['NULL_WITHOUT_SOURCE_VALUE'],missing['NULL_TOTAL'])
        self.assertEqual(p['nonempty_total']+missing['NULL_TOTAL'],p['field_value_total'])
        self.assertEqual(cats['UNCLASSIFIED'],0)
    def test_pilot_contract_and_recalculation(self):
        p=json.loads((ROOT/'PILOT_2026_01_VALIDATED_STATISTICS.json').read_text())
        self.assertEqual(len(p['statistics']),3)
        for row in p['statistics']:
            self.assertTrue(row['independent_recalculation_matches'])
            for key in ('period','variable','statistic','value','unit','expected_slots','observed_slots','coverage','provenance','estimated_count','conflict_count','methodology_version','uncertainty','publication_readiness','limitations','evidence_reference','snapshot_id'):
                self.assertIn(key,row)
            self.assertEqual(row['observed_slots'],8925)
            self.assertEqual(row['expected_slots'],8928)
        self.assertEqual(next(x for x in p['statistics'] if x['variable']=='outTemp')['publication_readiness'],'READY_WITH_DISCLOSED_LIMITATIONS')
        self.assertEqual(next(x for x in p['statistics'] if x['variable']=='outHumidity')['decision'],'REVIEW_REQUIRED_SENSOR_VALIDATION')
        self.assertEqual(next(x for x in p['statistics'] if x['variable']=='barometer')['decision'],'REVIEW_REQUIRED_SENSOR_VALIDATION')
    def test_candidates_reproduce_six_field_counts(self):
        p=json.loads((ROOT/'MONTHLY_PUBLICATION_CANDIDATES.json').read_text())
        self.assertEqual(p['candidate_count'],248)
        self.assertEqual(p['by_variable'],{'barometer':68,'outHumidity':45,'outTemp':54,'windDir':19,'windGust':31,'windSpeed':31})
        blocked=[r for r in p['candidates'] if r['variable']=='windDir' and r['value'] is None]
        self.assertEqual({r['period'] for r in blocked},{'2022-11'})
        self.assertTrue(all(r['coverage']==0 and r['selection_coverage']>=.99 and r['wind_direction_without_variant_speed_excluded']>0 for r in blocked))
        december=next(r for r in p['candidates'] if r['period']=='2022-12' and r['variable']=='windDir')
        self.assertLess(december['coverage'],.70)
        self.assertGreaterEqual(december['selection_coverage'],.99)
    def test_conflicts_are_partitioned_by_target_source_match(self):
        p=json.loads((ROOT/'HISTORICAL_CONFLICT_SUBTYPES_SUMMARY.json').read_text())
        t=p['totals']
        self.assertEqual(t['CONFLICTING_SOURCE_TOTAL'],4832556)
        self.assertEqual(t.get('TARGET_MATCHES_PRIMARY_WITH_LEGACY_DISAGREEMENT',0)+t.get('TARGET_MATCHES_PRIMARY',0)+t.get('TARGET_MATCHES_LEGACY_ONLY',0)+t.get('TARGET_NO_COMPATIBLE_SOURCE_MATCH',0),4832556)
        self.assertEqual(t['TARGET_NO_COMPATIBLE_SOURCE_MATCH'],3)
        self.assertEqual(t['requires_detailed_review'],3)
    def test_chmi_reference_is_regional_and_time_aligned(self):
        p=json.loads((ROOT/'PILOT_2026_01_EXTERNAL_VALIDATION.json').read_text())
        self.assertEqual(p['reference']['station_name'],'Vizovice')
        self.assertEqual(p['variables']['outTemp']['matched_10_min_pairs'],4457)
        self.assertGreater(p['variables']['outTemp']['correlation'],.9)
        self.assertIn('not recorded',p['geographic_and_method_limits']['loucka_sensor_coordinates'])
    def test_annual_temporal_selection_is_quantified(self):
        p=json.loads((ROOT/'ANNUAL_REPRESENTATIVENESS_REVIEW.json').read_text())
        years={x['year']:x for x in p['years']}
        y19={x['month']:x for x in years['2019']['months']}
        y23={x['month']:x for x in years['2023']['months']}
        self.assertGreater(y19['2019-01']['B_coverage'],.999)
        self.assertLess(y19['2019-07']['B_coverage'],.01)
        self.assertLess(y23['2023-01']['B_coverage'],.001)
        self.assertGreater(y23['2023-09']['B_coverage'],.99)

if __name__=='__main__':unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['ANNUAL_REPRESENTATIVENESS_REVIEW.json', 'HISTORICAL_CONFLICT_SUBTYPES_SUMMARY.json', 'MONTHLY_PUBLICATION_CANDIDATES.json', 'PILOT_2026_01_EXTERNAL_VALIDATION.json', 'PILOT_2026_01_VALIDATED_STATISTICS.json', 'PROVENANCE_COUNTS_CORRECTED.json'])
