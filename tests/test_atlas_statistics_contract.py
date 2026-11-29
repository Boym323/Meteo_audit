import json
import csv
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

class AtlasStatisticsContractTests(unittest.TestCase):
    def test_all_candidate_evidence_rows_match_required_contract(self):
        doc=json.loads((ROOT/'ATLAS_STATISTICS_CONTRACT.json').read_text())
        schema=doc['json_schema']['properties']['statistics']['items']
        required=set(schema['required'])
        self.assertEqual(doc['schema_version'],'2.0.0')
        self.assertEqual(len(doc['statistics']),248)
        self.assertEqual(doc['publication_authorized'],False)
        with (ROOT/'MONTHLY_PUBLICATION_CANDIDATES.json').open() as f:candidates=json.load(f)['candidates']
        with (ROOT/'MONTHLY_VALIDATION_RESULTS.json').open() as f:snapshot=json.load(f)['snapshot_id']
        self.assertEqual(doc['snapshot_id'],snapshot)
        self.assertEqual({(r['period'],r['variable']) for r in doc['statistics']},{(r['period'],r['variable']) for r in candidates})
        with (ROOT/'STATISTICAL_PUBLICATION_DECISIONS_V3.csv').open(newline='') as f:
            decisions={(r['period'],r['variable']):r for r in csv.DictReader(f) if r['scope']=='MONTHLY' and r['statistic']=='MEAN'}
        for row in doc['statistics']:
            with self.subTest(statistic=row['statistic_id']):
                self.assertTrue(required.issubset(row))
                self.assertFalse(row['publication_authorized'])
                self.assertEqual(row['snapshot_id'],doc['snapshot_id'])
                self.assertTrue(row['period_start'].startswith(row['period']))
                self.assertLessEqual(row['period_start'],row['period_end'])
                self.assertLessEqual(row['coverage'],1)
                self.assertTrue(row['evidence_reference'].startswith('MONTHLY_VALIDATION_RESULTS.json#'))
                if row['time_coverage'] is not None:self.assertLessEqual(row['time_coverage'],1)
                self.assertEqual(row['publication_readiness'],decisions[(row['period'],row['variable'])]['publication_readiness'])

    def test_schema_does_not_conflate_readiness_and_authorization(self):
        doc=json.loads((ROOT/'ATLAS_STATISTICS_CONTRACT.json').read_text())
        props=doc['json_schema']['properties']['statistics']['items']['properties']
        self.assertEqual(props['publication_authorized']['type'],'boolean')
        self.assertEqual(props['publication_readiness']['type'],'string')
        self.assertFalse(any(row['publication_authorized'] for row in doc['statistics']))
        self.assertTrue(any(row['reference_validation'] is not None for row in doc['statistics']))
        protected_q1=[row for row in doc['statistics'] if row['period'] in {'2018-01','2018-02','2018-03'}]
        self.assertTrue(all(row['publication_readiness']=='PROTECTED' for row in protected_q1))

    def test_preview_is_local_filterable_and_uses_contract_only(self):
        page=(ROOT/'atlas_preview/index.html').read_text()
        self.assertIn("fetch('../ATLAS_STATISTICS_CONTRACT.json')",page)
        self.assertIn('id="filter"',page)
        self.assertIn("addEventListener('input',render)",page)
        self.assertIn('Publication authorized: ${d.publication_authorized}',page)
        self.assertNotIn('<script src="http',page)

if __name__=='__main__': unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['ATLAS_STATISTICS_CONTRACT.json', 'atlas_preview/index.html'])
