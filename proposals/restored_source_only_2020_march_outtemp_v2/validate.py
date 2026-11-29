#!/usr/bin/env python3
import json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent;ops=json.loads((p/'corrections.json').read_text());src=json.loads((p/'source_snapshot.json').read_text());meta=json.loads((p/'candidate_metadata.json').read_text());refs=json.loads((p/'regional_context_snapshot.json').read_text());loc=json.loads((p/'local_target_state.json').read_text());man=json.loads((p/'manifest.json').read_text())
assert len(ops)==len(src)==len(meta)==len(refs)==len(loc)==4 and len({x['timestamp'] for x in ops})==4
for o,s,m,r,l in zip(ops,src,meta,refs,loc):
 assert o['operation']=='insert' and o['variable']=='outTemp' and o['us_units']==16 and o['expected_old_value'] is None and o['new_value']==o['source_value']==s['source_values']['outTemp']==m['source_value']
 assert 'RESTORED' in o['reason'] and 'MODERATE provenance' in o['reason'] and 'Uncertainty:' in o['reason']
 assert s['usUnits']==17 and o['us_units']==16 and m['source_usUnits']==17 and m['target_usUnits']==16 and s['interval']==5 and s['change_events']==0 and s['source_databases']==['old_weewx','weewx_WH1080'] if 'source_databases' in s else s['usUnits']==17 and s['interval']==5 and s['change_events']==0
 assert s['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':False,'old_weewx':True,'weewx_WH1080':True}
 assert m['classification']=='RESTORED' and m['confidence']=='MODERATE' and m['approval']=='NOT_APPROVED' and m['actual_mcp_dry_run']=='NOT_RUN' and m['application']=='NOT_APPLIED'
 assert (len(r['rows'])==25 if 'rows' in r else r['n_1h']==25 and r['exact_n']==1)
 assert l['target_exists'] is False
assert [x['timestamp'] for x in ops]==[1582118400,1583059200,1583078400,1583097600]
batch=json.loads((p/'weather_mcp_batches.json').read_text()); assert batch['batch_count']==1 and batch['batches'][0]['size']==4 and batch['batches'][0]['operations']==ops
for x in man['files']:
 b=(p/x['path']).read_bytes();assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256'],x['path']
print('PASS: four RESTORED/MODERATE outTemp proposals (source METRICWX=17, target METRIC=16), per-archive state, source continuity, reference and local context, case exclusion, manifest; no writes.')
