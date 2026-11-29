"""Offline-only simulation; does not import database libraries."""
import json,hashlib
from pathlib import Path
R=Path(__file__).resolve().parent
ops=json.loads((R/'corrections.json').read_text());e=json.loads((R/'evidence.json').read_text());t=json.loads((R/'target_snapshot.json').read_text())
assert len(ops)==1 and ops[0]['operation']=='insert' and ops[0]['timestamp']==t['target_timestamp']
assert t['row_present'] is False and not t['change_events']
assert ops[0]['new_value']==e['source_measurements']['old_weewx']['outTemp']==e['source_measurements']['weewx_WH1080']['outTemp']
assert e['source_measurements']['old_weewx']['outHumidity']==e['source_measurements']['weewx_WH1080']['outHumidity']==33
before={};after={ops[0]['timestamp']:{'usUnits':16,'interval':5,'outTemp':ops[0]['new_value'],'outHumidity':None,'rain':None,'rainRate':None,'windSpeed':None}}
assert all(after[ops[0]['timestamp']][k] is None for k in ['outHumidity','rain','rainRate','windSpeed'])
payload=json.dumps(ops,sort_keys=True,separators=(',',':')).encode()
out={'status':'PASS_LOCAL_SIMULATION_ONLY','database_access':'NONE','database_writes':0,'operations':1,'physical_new_rows':1,'RESTORED_outTemp':1,'REVIEW_REQUIRED_outHumidity':1,'other_fields_zero_filled':False,'source_copies_independence_assumed':False,'payload_sha256':hashlib.sha256(payload).hexdigest(),'simulated_row':after[ops[0]['timestamp']]}
# The committed simulation artifact is immutable; result is printed for reproducibility.;print(json.dumps(out))
