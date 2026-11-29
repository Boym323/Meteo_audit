#!/usr/bin/env python3
import csv,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent;m=json.loads((p/'manifest.json').read_text());meta=json.loads((p/'candidate_metadata.json').read_text());ops=json.loads((p/'corrections.json').read_text());rev=list(csv.DictReader((p/'review_required.csv').open()));b=json.loads((p/'weather_mcp_batches.json').read_text());sim=json.loads((p/'simulation.json').read_text())
assert m['revision']=='v2.1'
assert len(meta)==107 and len(ops)==21 and len(rev)==86
assert (m['restored_count'],m['estimated_count'],m['review_required_count'],m['missing_count'])==(0,21,86,0)
assert sum(x['p3_v2_status']=='ESTIMATED' for x in meta)==21
assert sum(x.get('p3_v2_status')=='REVIEW_REQUIRED_FILTER_INPUT_PROVENANCE' for x in meta)==3
assert len({int(x['timestamp']) for x in ops})==21 and len({int(x['timestamp']) for x in rev})==86
review_targets={1556184600,1556184900,1556185200}
by_ts={int(x['timestamp']):x for x in meta}
assert {t for t,x in by_ts.items() if x.get('p3_v2_status')=='REVIEW_REQUIRED_FILTER_INPUT_PROVENANCE'}==review_targets
events={int(e['change_id']):e for t in review_targets for e in by_ts[t]['filter_input_history']['context_history_events']}
assert len(events)==2 and {(int(e['source_time']),float(e['new_value']),e['batch_key'],e['change_state']) for e in events.values()}=={(1556184300,44.9,'humidity-2019-apr-month-097-v3','applied'),(1556185500,44.8,'humidity-2019-apr-month-097-v3','applied')}
assert all(by_ts[t]['filter_input_history']['endpoint_filter_history_event_count']==0 for t in set(by_ts)-review_targets if by_ts[t].get('p3_v2_status')=='ESTIMATED')
assert all(o['variable']=='outTemp' for o in ops)
with (p/'corrections.csv').open(newline='') as f: csv_ops=list(csv.DictReader(f))
assert {int(o['timestamp']) for o in csv_ops}=={int(o['timestamp']) for o in ops}
assert sum(r.get('disposition')=='REVIEW_REQUIRED_FILTER_INPUT_PROVENANCE' for r in rev)==3
assert b['batches'][0]['size']==21 and b['batches'][0]['episodes']==13 and not b['batches'][0]['episode_split']
assert sim['physical_archive_rows_created_if_applied']==21 and sim['whole_row_inserts']==21
assert json.loads((p/'uncertainty_contract.json').read_text())['uncertainty']['individual_prediction_interval_guaranteed'] is False
assert json.loads((p/'dependency_metadata.json').read_text())['synthetic_zero_rain_prohibited'] is True
offline=json.loads((p/'offline_simulation_v2_1.json').read_text())
assert offline['status']=='PASS_LOCAL_SIMULATION_ONLY' and offline['operations']==21 and offline['episodes']==13
assert offline['uncertainty'].find('not guaranteed individual prediction intervals')>=0
for op in ops:
    assert 'ESTIMATED' in op['reason'] and 'not guaranteed individual prediction intervals' in op['reason'].lower()
for name,v in m['artifacts'].items():
 q=p/name;raw=q.read_bytes();assert len(raw)==v['bytes'] and hashlib.sha256(raw).hexdigest()==v['sha256'],name
print('PASS: P3 v2.1 counts, RH provenance review, batches, row semantics, uncertainty contract, artifact hashes')
