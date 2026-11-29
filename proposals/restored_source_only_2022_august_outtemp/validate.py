#!/usr/bin/env python3
import json,hashlib,datetime,csv
from pathlib import Path
r=Path(__file__).resolve().parent
ops=json.loads((r/'corrections.json').read_text()); meta=json.loads((r/'candidate_metadata.json').read_text()); pres=json.loads((r/'per_target_archive_presence.json').read_text()); batches=json.loads((r/'weather_mcp_batches.json').read_text()); man=json.loads((r/'manifest.json').read_text())
assert len(ops)==len(meta)==65 and len({o['timestamp'] for o in ops})==65
assert all(o['operation']=='insert' and o['variable']=='outTemp' and o['new_value']==o['source_value'] and o['expected_old_value'] is None for o in ops)
assert all('RESTORED' in o['reason'] and 'MODERATE provenance' in o['reason'] for o in ops)
regional=json.loads((r/'regional_reference_snapshot.json').read_text())
assert sum('neighbor_review' in x for x in regional['records'])==12 and all(x['neighbor_review']['disposition']=='ELIGIBLE_RESTORED_MODERATE' for x in regional['records'] if 'neighbor_review' in x)
assert len(regional['records'])==65 and {x['timestamp'] for x in regional['records']}=={o['timestamp'] for o in ops}
assert all(x['regional_reference']['temperature_c'] is not None and x['plausibility']['exact_time_identity'] and x['plausibility']['source_unit_metric_16'] and x['plausibility']['declared_interval_5_min'] and x['plausibility']['no_per_row_truth_claim'] for x in regional['records'])
assert all(m['classification']=='RESTORED' and m['confidence']=='MODERATE' and m['source_evidence']['reconstruction_change_events']==0 for m in meta)
assert all(m['source_evidence']['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':True,'old_weewx':False,'weewx_WH1080':False} for m in meta)
assert sum(b['size'] for b in batches['batches'])==65 and max(b['size'] for b in batches['batches'])<=50
assert [b['size'] for b in batches['batches']]==[50,15]
assert len(pres['targets'])==65 and all(x['outTemp'] is not None for x in [m['source_evidence']['source_values'] for m in meta])
for x in man['files']:
 p=r/x['path']; b=p.read_bytes(); assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256'],x['path']
print('PASS: 65 RESTORED/MODERATE inserts; exact per-target source-first and regional plausibility evidence; batch limit; manifest; no writes.')
