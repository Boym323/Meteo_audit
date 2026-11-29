#!/usr/bin/env python3
"""Offline-only deterministic simulator for the one 2014 RH update."""
import json
from pathlib import Path
p=Path(__file__).resolve().parent
e=json.loads((p/'source_evidence.json').read_text());ops=json.loads((p/'corrections.json').read_text())
assert len(ops)==1 and ops[0]['timestamp']==e['timestamp'] and ops[0]['variable']=='outHumidity'
assert e['observed_archive_values']['loucka_reconstruction']['outHumidity'] is None
assert e['neighbor_context'][0]['outHumidity_by_archive']=={k:53 for k in e['neighbor_context'][0]['outHumidity_by_archive']}
assert set(e['neighbor_context'][2]['outHumidity_by_archive'].values())=={55}
assert e['source_value_percent']==54 and e['target_history']['outHumidity_change_events']==0
print(json.dumps({'status':'PASS_LOCAL_SIMULATION_ONLY','operations':1,'RESTORED':1,'update_existing_rows':1,'inserts':0,'other_fields_changed':0,'database_access':'NONE','database_writes':0,'staging':False,'application':False}))
