"""Local deterministic validator for the proposal package; no DB access."""
import csv,json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
ops=json.loads((R/'corrections.json').read_text());meta=json.loads((R/'candidate_metadata.json').read_text());batch=json.loads((R/'weather_mcp_batches.json').read_text());sim=json.loads((R/'simulation.json').read_text())
assert len(ops)==1 and ops[0]['variable']=='outTemp' and ops[0]['new_value']==8.56666666666667
assert meta['classification_by_variable']['outTemp']=='RESTORED' and meta['classification_by_variable']['outHumidity']=='REVIEW_REQUIRED'
assert batch['batch_count']==1 and batch['batches'][0]['size']==1 and batch['batches'][0]['database_write_or_staging'] is False
assert sim['status']=='PASS_LOCAL_SIMULATION_ONLY' and sim['database_writes']==0 and not sim['other_fields_zero_filled']
with (R/'corrections.csv').open(newline='') as f: rows=list(csv.DictReader(f))
assert len(rows)==1 and rows[0]['operation']=='insert' and rows[0]['variable']=='outTemp'
manifest=json.loads((R/'manifest.json').read_text())
for x in manifest['files']:
 b=(R/x['path']).read_bytes();assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256']
print(json.dumps({'status':'PASS_LOCAL_PACKAGE_VALIDATION','operations':1,'RESTORED':1,'REVIEW_REQUIRED_fields':1,'manifest_entries':len(manifest['files']),'database_access':'NONE'}))
