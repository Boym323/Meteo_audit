#!/usr/bin/env python3
"""Offline deterministic simulation for active P3 v2.1 (21 ESTIMATED / 13 episodes)."""
import argparse, csv, json, math
from pathlib import Path

P = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output', type=Path, required=True, help='new local JSON output path')
args = parser.parse_args()
meta = json.loads((P/'candidate_metadata.json').read_text())
ops = json.loads((P/'corrections.json').read_text())
batches = json.loads((P/'weather_mcp_batches.json').read_text())
with (P/'review_required.csv').open(newline='', encoding='utf-8') as stream:
    reviews = list(csv.DictReader(stream))
assert len(meta) == 107 and len(ops) == 21 and len(reviews) == 86
by_time = {int(x['timestamp']): x for x in meta}
assert len(by_time) == 107
op_keys = {(int(x['timestamp']), x['variable']) for x in ops}
assert len(op_keys) == len(ops)
for op in ops:
    t = int(op['timestamp']); m = by_time[t]
    assert op['operation'] == 'insert' and op['variable'] == 'outTemp'
    assert op['expected_old_value'] is None and op['us_units'] == 16 and op['interval_minutes'] == 5
    assert m['classification'] == 'ESTIMATED' and m['p3_v2_status'] == 'ESTIMATED'
    assert all(present is False for present in m['exact_source_rows_by_archive'].values())
    left, right = m['left'], m['right']
    value = left['v'] + (right['v']-left['v'])*(t-left['t'])/(right['t']-left['t'])
    rounded = math.floor(value*100+0.5)/100
    assert math.isclose(rounded, op['new_value'], rel_tol=0, abs_tol=1e-9)
    assert 'ESTIMATED' in op['reason'] and 'not guaranteed individual prediction intervals' in op['reason'].lower()
assert batches['batch_count'] == 1
assert batches['batches'][0]['size'] == 21 and batches['batches'][0]['episodes'] == 13
assert batches['max_batch_size'] == 50 and batches['batches'][0]['episode_split'] is False
assert sum(x.get('p3_v2_status') == 'REVIEW_REQUIRED_FILTER_INPUT_PROVENANCE' for x in meta) == 3
assert sum(str(x.get('p3_v2_status','')).startswith('REVIEW_REQUIRED') for x in meta) == 86
result = {
    'schema':'p3-offline-simulation-v2.1', 'status':'PASS_LOCAL_SIMULATION_ONLY',
    'active_revision':'v2.1', 'targets':107, 'RESTORED':0, 'ESTIMATED':21,
    'REVIEW_REQUIRED':86, 'MISSING':0, 'operations':21,
    'physical_rows_if_applied':21, 'batches':1, 'batch_size':21,
    'episodes':13, 'episode_split':False, 'source_first_gate':'PASS_21_NO_EXACT_SOURCE_ROWS',
    'interpolation_math':'PASS_21_OF_21',
    'uncertainty':'Conditional empirical holdout quantiles are not guaranteed individual prediction intervals.',
    'database_access':'NONE', 'database_writes':0, 'staging':False, 'application':False
}
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
print(json.dumps(result, ensure_ascii=False))
