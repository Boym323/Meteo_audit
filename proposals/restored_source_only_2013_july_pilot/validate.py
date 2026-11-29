#!/usr/bin/env python3
"""Deterministic package validator; reads local files only, never connects to a DB."""
import csv, hashlib, json
from pathlib import Path
R=Path(__file__).resolve().parent
ops=json.loads((R/'corrections.json').read_text())
meta=json.loads((R/'candidate_metadata.json').read_text())
sim=json.loads((R/'simulation.json').read_text())
batches=json.loads((R/'weather_mcp_batches.json').read_text())
assert len(ops)==7 and all(x['classification']=='RESTORED' for x in meta)
assert all(o['reason'].startswith('RESTORED;') and 'MODERATE provenance' in o['reason'] for o in ops)
source=json.loads((R/'source_snapshot.json').read_text())
assert source['cadence_interpretation']['declared_archive_interval_minutes']==5 and source['cadence_interpretation']['observed_source_timestamp_cadence_seconds']==600
assert len(meta)==4 and len({x['timestamp'] for x in meta})==4
assert len({(x['timestamp'],x['variable']) for x in ops})==7
assert len(ops)<=50 and batches['batch_count']==1 and batches['batches'][0]['size']==7 and batches['batches'][0]['episode_split'] is False
assert sim['status']=='PASS_LOCAL_SIMULATION_ONLY' and sim['database_writes']==0
assert sim['physical_new_rows']==3 and sim['existing_row_updates']==1 and sim['zero_fill_created'] is False
with (R/'corrections.csv').open(newline='') as f: rows=list(csv.DictReader(f))
assert len(rows)==len(ops)
for a,b in zip(ops,rows):
 assert int(b['timestamp'])==a['timestamp'] and b['variable']==a['variable'] and float(b['new_value'])==float(a['new_value']) and b['operation']==a['operation']
assert [x['operation'] for x in ops]==['insert','update','insert','update','insert','update','update']
assert {x['variable'] for x in ops}=={'outTemp','outHumidity'}
print(json.dumps({'status':'PASS_LOCAL_PACKAGE_VALIDATION','records':len(meta),'operations':len(ops),'manifest_present':(R/'manifest.json').exists(),'database_access':'NONE'}))
manifest=json.loads((R/'manifest.json').read_text())
for item in manifest['files']:
 p=R/item['path']; assert p.is_file() and p.stat().st_size==item['bytes'] and hashlib.sha256(p.read_bytes()).hexdigest()==item['sha256']
