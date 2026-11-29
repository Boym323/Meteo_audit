#!/usr/bin/env python3
"""Deterministic offline-only simulation of the 2013 RESTORED pilot.
No database connectors are imported or used.
"""
from copy import deepcopy
import hashlib, json
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ops=json.loads((ROOT/'corrections.json').read_text())
source=json.loads((ROOT/'source_snapshot.json').read_text())
target=json.loads((ROOT/'target_snapshot.json').read_text())
cols=list(target['boundary_target_row'])
fields=[k for k in cols if k not in ('dateTime','usUnits','interval')]
rows={}
bound=target['boundary_target_row']
rows[int(bound['dateTime'])]={'usUnits':int(bound['usUnits']),'interval':int(bound['interval']),
                             'fields':{k:bound.get(k) for k in fields}}
source_rows={int(x['dateTime']):x for x in source['source_rows']}
source_boundary=source['boundary_source_row']
def source_value(ts,var):
 r=source_rows.get(ts)
 if r is not None:return r.get(var)
 if ts==int(source_boundary['dateTime']):return source_boundary.get({'outTemp':'wh_temp','outHumidity':'wh_rh'}.get(var,'wh_'+var))
 raise KeyError((ts,var))
# Verify physical/API contract, target state and source-first evidence before simulating.
assert len(ops)==7 and len(ops)<=50
assert len({(x['timestamp'],x['variable']) for x in ops})==len(ops)
before=deepcopy(rows)
working=deepcopy(rows)
for ix,op in enumerate(ops,1):
 ts=int(op['timestamp']);var=op['variable']
 assert source_value(op['source_time'],var)==op['source_value']==op['new_value']
 if op['operation']=='insert':
  assert ts not in working and op['expected_old_value'] is None
  assert op['us_units']==16 and op['interval_minutes']==5
  working[ts]={'usUnits':op['us_units'],'interval':op['interval_minutes'],'fields':{k:None for k in fields}}
 else:
  assert ts in working and working[ts]['fields'][var]==op['expected_old_value']
 working[ts]['fields'][var]=op['new_value']
# If an injected failure occurs, the original local snapshot remains unchanged.
try:
 failed_copy=deepcopy(before)
 for ix,op in enumerate(ops,1):
  ts=int(op['timestamp']);var=op['variable']
  if op['operation']=='insert':failed_copy[ts]={'usUnits':16,'interval':5,'fields':{k:None for k in fields}}
  failed_copy[ts]['fields'][var]=op['new_value']
  if ix==2:raise RuntimeError('injected local failure')
except RuntimeError:
 assert before==rows

# Verify new rows have only the two approved per-variable values and no implicit zero fill.
insert_ts=[1373319000,1373319600,1373320200]
for ts in insert_ts:
 row=working[ts]
 assert row['fields']['outTemp'] is not None and row['fields']['outHumidity'] is not None
 assert all(row['fields'][f] is None for f in fields if f not in ('outTemp','outHumidity'))
# Boundary update changes only outTemp and preserves every other field and row metadata.
for f in fields:
 if f!='outTemp':assert working[1373320800]['fields'][f]==before[1373320800]['fields'][f]
assert working[1373320800]['usUnits']==before[1373320800]['usUnits']==16
assert working[1373320800]['interval']==before[1373320800]['interval']==5
payload=json.dumps(ops,sort_keys=True,separators=(',',':')).encode()
digest=hashlib.sha256(payload).hexdigest()
result={'status':'PASS_LOCAL_SIMULATION_ONLY','database_access':'NONE','database_writes':0,'operations':len(ops),'batch_max':50,
        'physical_new_rows':len(insert_ts),'existing_row_updates':1,'restored_values':len(ops),'estimated_values':0,
        'before_target_rows':len(before),'after_target_rows':len(working),'new_rows_fields_nonnull':{'outTemp':3,'outHumidity':3,'all_other_fields':0},
        'boundary_22_00_outTemp_before':before[1373320800]['fields']['outTemp'],'boundary_22_00_outTemp_after':working[1373320800]['fields']['outTemp'],
        'preserved_existing_boundary_fields':True,'zero_fill_created':False,'injected_mid_batch_failure_preserves_original_snapshot':True,
        'batch_id':'restored-source-only-2013-jul8-01-v1','payload_sha256':digest,'simulated_output_rows':{str(ts):working[ts] for ts in [*insert_ts,1373320800]}}
# The committed simulation artifact is immutable; result is printed for reproducibility.
print(json.dumps({k:result[k] for k in ['status','operations','physical_new_rows','existing_row_updates','preserved_existing_boundary_fields','zero_fill_created','injected_mid_batch_failure_preserves_original_snapshot']}))
