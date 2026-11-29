#!/usr/bin/env python3
import csv,json,hashlib
from pathlib import Path
p=Path(__file__).resolve().parent
ops=json.loads((p/'corrections.json').read_text());src=json.loads((p/'source_snapshot.json').read_text());meta=json.loads((p/'candidate_metadata.json').read_text());refs=json.loads((p/'regional_context_snapshot.json').read_text());local=json.loads((p/'local_target_state.json').read_text());manifest=json.loads((p/'manifest.json').read_text())
assert len(ops)==len(src)==len(meta)==len(refs)==2 and len({o['timestamp'] for o in ops})==2
for o,m,s,r in zip(ops,meta,src,refs):
 t=o['timestamp'];assert o['variable']=='outTemp' and o['operation']=='insert' and o['expected_old_value'] is None and o['new_value']==o['source_value']==s['source_values']['outTemp']==m['source_value']
 assert 'RESTORED' in o['reason'] and 'MODERATE provenance' in o['reason'] and 'Uncertainty:' in o['reason']
 assert s['source_databases']==['old_weewx','weewx_WH1080'] and s['usUnits']==17 and s['interval']==5 and s['change_events']==0
 assert s['source_values']['outTemp']==s['source_context_5min']['before']['outTemp'] or abs(s['source_values']['outTemp']-s['source_context_5min']['before']['outTemp'])<=0.2
 assert abs(s['source_values']['outTemp']-s['source_context_5min']['after']['outTemp'])<=0.2
 assert s['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':False,'old_weewx':True,'weewx_WH1080':True}
 assert len(r['rows'])==25 and m['context_field_flags']['outHumidity'].startswith('REVIEW_REQUIRED') and local[str(t)]['target_exists'] is False
 assert m['classification']=='RESTORED' and m['confidence']=='MODERATE' and m['approval']=='NOT_APPROVED' and m['actual_mcp_dry_run']=='NOT_RUN' and m['application']=='NOT_APPLIED'
for item in manifest['files']:
 b=(p/item['path']).read_bytes();assert len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256'],item['path']
print('PASS: two source-only outTemp RESTORED/MODERATE candidates; field-separated RH exclusion; exact-copy, context, target state, uncertainty, manifest; no writes.')
