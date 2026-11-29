#!/usr/bin/env python3
import csv,hashlib,json,math
from datetime import datetime,timezone
from pathlib import Path
P=Path(__file__).resolve().parent
E=json.loads((P/'evidence_snapshot.json').read_text())
C=json.loads((P/'corrections.json').read_text())
M=json.loads((P/'manifest.json').read_text())
assert E['timestamp']==1546297200 and E['timestamp_utc']=='2018-12-31T23:00:00Z'
assert 2018 != 2021 and not E['timestamp_utc'].startswith('2018-01')
assert E['source_rows']['old_weewx']['usUnits']==17 and E['source_rows']['weewx_WH1080']['usUnits']==17
assert E['source_rows']['old_weewx']['interval']==5 and E['source_rows']['weewx_WH1080']['interval']==5
assert E['archive_presence']['loucka_reconstruction'] is True
assert E['archive_presence']['pocasi_loucka_eu_old'] is False and E['archive_presence']['pocasi_loucka_eu'] is False and E['archive_presence']['pocasi_loucka_eu_GW1000'] is False
assert E['target_row']['numeric_field_count']==77 and E['target_row']['nonnull_fields']==['outTemp']
assert len(E['existing_change_history'])==1 and E['existing_change_history'][0]['id']==119668 and E['existing_change_history'][0]['variable']=='outTemp'
assert E['copy_conflict_fields'] and len(E['copy_conflict_fields'])==22
assert len(C)==7 and len({(x['timestamp'],x['variable']) for x in C})==7
review=json.loads((P/'review_required.json').read_text())
assert len(review)==42 and len({x['variable'] for x in review})==42
assert not ({x['variable'] for x in C} & {x['variable'] for x in review})
assert M['classification_counts']=={'RESTORED':7,'ESTIMATED':0,'REVIEW_REQUIRED':42,'MISSING':0,'ALREADY_RESTORED':1}
assert all(x['operation']=='update' and x['expected_old_value'] is None for x in C)
assert all(x['timestamp']==E['timestamp'] and x['source_time']==E['timestamp'] and x['source_database']=='old_weewx' for x in C)
assert all(E['source_rows']['old_weewx'][x['variable']]==E['source_rows']['weewx_WH1080'][x['variable']]==x['source_value'] for x in C)
for x in C:
 var=x['variable'];meta=E['selected_fields'][var]
 assert math.isclose(x['new_value'],meta['proposed_target_value'],rel_tol=0,abs_tol=1e-12)
 assert E['target_row']['values'][var] is None
assert {x['variable'] for x in C}==set(E['selected_fields'])
# Validate matching transformations against adjacent source and local target rows.
source={r['dateTime']:r for r in E['source_neighbors']['old_weewx']}
target={r['dateTime']:r for r in E['target_neighbors']}
for x in C:
 factor=E['unit_contract']['factors'][x['variable']]
 for ts in (E['timestamp']-900,E['timestamp']-600,E['timestamp']-300,E['timestamp']+300,E['timestamp']+600,E['timestamp']+900):
  assert ts in source and ts in target
  sv=source[ts][x['variable']];tv=target[ts][x['variable']]
  assert sv is not None and tv is not None
  assert math.isclose(float(sv)*factor,float(tv),rel_tol=0,abs_tol=1e-8),(x['variable'],ts,sv,tv,factor)
B=json.loads((P/'weather_mcp_batches.json').read_text());assert len(B)==1 and len(B[0]['corrections'])==7 and len(B[0]['corrections'])<=50 and B[0]['execution']=='NOT_RUN'
assert not any(x['operation']=='insert' for x in C)
S=json.loads((P/'simulation.json').read_text());assert S['database_access']=='none' and S['database_writes']==0 and S['staging'] is False and S['nonnull_before']==1 and S['nonnull_after']==8 and S['insert_operations']==0
with (P/'corrections.csv').open() as f: assert sum(1 for _ in csv.DictReader(f))==7
with (P/'excluded_cases.csv').open() as f: assert any(x['variable']=='outTemp' and x['classification']=='ALREADY_RESTORED' for x in csv.DictReader(f))
for item in M['artifacts'].values():
 b=(P/item['path']).read_bytes();assert len(b)==item['bytes'] and hashlib.sha256(b).hexdigest()==item['sha256'],item['path']
print('PASS: seven RESTORED updates, provenance, unit conversions, neighbors, no duplicate insert, offline simulation, and package artifact hashes.')
