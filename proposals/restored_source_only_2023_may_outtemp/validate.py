#!/usr/bin/env python3
import csv,hashlib,json,math
from pathlib import Path
p=Path(__file__).resolve().parent
ops=json.loads((p/'corrections.json').read_text());meta=json.loads((p/'candidate_metadata.json').read_text());src=json.loads((p/'source_snapshot.json').read_text());refs=json.loads((p/'regional_reference_snapshot.json').read_text());presence=json.loads((p/'per_target_archive_presence.json').read_text());state=json.loads((p/'source_first_state.json').read_text());base=json.loads((p/'neighbor_reference_baseline.json').read_text());batches=json.loads((p/'weather_mcp_batches.json').read_text());manifest=json.loads((p/'manifest.json').read_text())
assert len(ops)==len(meta)==len(src)==len(refs)==190 and len({o['timestamp'] for o in ops})==190
assert all(o['operation']=='insert' and o['variable']=='outTemp' and o['expected_old_value'] is None and o['new_value']==o['source_value'] for o in ops)
assert all('RESTORED' in o['reason'] and 'MODERATE provenance' in o['reason'] and 'uncertainty' in o['reason'].lower() for o in ops)
assert all(r['usUnits']==16 and r['interval']==5 and r['outTemp'] is not None and r['dateTime']%300==0 and r['reconstruction_row_exists']==0 and r['change_event_count']==0 for r in src)
assert all(m['classification']=='RESTORED' and m['confidence']=='MODERATE' and m['source_evidence']['target_change_events_all_variables']==0 for m in meta)
assert all(m['source_evidence']['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':True,'old_weewx':False,'weewx_WH1080':False} for m in meta)
assert all(m['source_evidence']['quality_checks']['source_archive_row_present'] is True and m['source_evidence']['quality_checks']['target_absent_in_other_five_archives'] is True and 'target_absent_all_archives' not in m['source_evidence']['quality_checks'] for m in meta)
assert json.loads((p/'lineage_decision.json').read_text())['source_target_presence_by_database']['pocasi-loucka.eu_old'] is True
assert int(state['eu_old_rows'])==int(state['eu_old_unique_timestamps'])==int(state['eu_old_outTemp_nonnull'])==int(state['expected_unit_interval_rows'])==190
assert all(state[k]==0 for k in ('reconstruction_rows','eu_rows','gw1000_rows','old_weewx_rows','wh1080_rows','target_timestamps_with_any_change_event','target_timestamps_with_outTemp_event'))
assert len(refs)==190 and len({int(x['observed_at_utc']) for x in refs})==190
b={x['segment']:x for x in base};s=b['SOURCE_GAP_2023_MAY']
assert int(s['rows_total'])==int(s['station_temp_nonnull'])==int(s['exact_reference_pairs'])==190
assert math.isclose(float(s['station_minus_reference_bias_c']),0.99343567251462,abs_tol=1e-9)
assert math.isclose(float(s['station_reference_mae_c']),1.0124122807017544,abs_tol=1e-9)
assert [x['size'] for x in batches['batches']]==[50,50,50,40] and sum(x['size'] for x in batches['batches'])==190
for f in manifest['files']:
 q=p/f['path'];raw=q.read_bytes();assert len(raw)==f['bytes'] and hashlib.sha256(raw).hexdigest()==f['sha256'],f['path']
print('PASS: 190 RESTORED/MODERATE source-only outTemp inserts; six-archive target absence and history; 190 exact LuhaMet pairs; 30-day baseline; 4 batches <=50; manifest; no writes.')
