#!/usr/bin/env python3
"""Deterministic validation of the local proposal package and its source contract."""
import csv,hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
ops=json.loads((R/'corrections.json').read_text())
meta=json.loads((R/'candidate_metadata.json').read_text())
manifest=json.loads((R/'manifest.json').read_text())
batches=json.loads((R/'weather_mcp_batches.json').read_text())
assert len(ops)==27 and len(meta)==27
assert len({x['timestamp'] for x in ops})==27
assert all(x['operation']=='insert' and x['variable']=='outTemp' for x in ops)
assert all(x['expected_old_value'] is None and x['us_units']==16 and x['interval_minutes']==5 for x in ops)
assert all(x['new_value']==x['source_value'] for x in ops)
assert all(x['classification']=='RESTORED' and x['confidence']=='MODERATE' for x in meta)
assert all(x['source_evidence']['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':False,'old_weewx':True,'weewx_WH1080':True} for x in meta)
assert all(x['source_evidence']['archive_row_presence_by_database']=={'loucka_reconstruction':False,'pocasi-loucka.eu':False,'pocasi-loucka.eu_GW1000':False,'pocasi-loucka.eu_old':False,'old_weewx':True,'weewx_WH1080':True} for x in meta)
assert all(x['source_evidence']['old_weewx']['outTemp']==x['source_evidence']['weewx_WH1080']['outTemp'] for x in meta)
assert all(x['source_evidence']['review_flags']['three_point_constant_source_temperature'] is False for x in meta)
assert batches['batch_count']==1 and batches['batches'][0]['size']==27 and batches['max_batch_size']==50
assert batches['batches'][0]['database_write_or_staging'] is False
# Check operation uniqueness against active packages. Explicitly ignore the retained
# P3 v1 working directory because its README and SUPERSEDED marker prohibit use.
active_pairs={ (x['timestamp'],x['variable']) for x in ops }
for other in (R.parent).rglob('corrections.json'):
    if other.parent==R:
        continue
    marker=other.parent/'SUPERSEDED.md'
    readme=other.parent/'README.md'
    if marker.exists() or (readme.exists() and 'SUPERSEDED' in readme.read_text()[:300]):
        continue
    try:
        rows=json.loads(other.read_text())
    except (ValueError,OSError):
        continue
    if isinstance(rows,dict):
        rows=rows.get('corrections',[])
    if not isinstance(rows,list):
        continue
    for row in rows:
        if isinstance(row,dict) and 'timestamp' in row and 'variable' in row:
            pair=(row['timestamp'],row['variable'])
            assert pair not in active_pairs, f'active cross-package duplicate {pair}: {other}'
with (R/'excluded_cases.csv').open(newline='') as f:
    excluded=list(csv.DictReader(f))
assert len(excluded)==1437
assert len({x['timestamp'] for x in excluded})==1437
assert sum(x['disposition']=='REVIEW_REQUIRED' for x in excluded)==6
assert not ({x['timestamp'] for x in excluded} & {str(x['timestamp']) for x in ops})
with (R/'field_exclusions.csv').open(newline='') as f:
    field_exclusions=list(csv.DictReader(f))
assert len(field_exclusions)==35 and all(x['variable']=='outHumidity' and x['disposition']=='REVIEW_REQUIRED' for x in field_exclusions)
for e in manifest['files']:
    p=R/e['path']; b=p.read_bytes()
    assert len(b)==e['bytes'] and hashlib.sha256(b).hexdigest()==e['sha256'],e['path']
for p in [R/'source_evidence.sql']:
    q=p.read_text().upper()
    assert q.lstrip().startswith('-- READ-ONLY')
    assert not any(x in q for x in ('INSERT ','UPDATE ','DELETE ','REPLACE '))
sim=json.loads((R/'offline_simulation.json').read_text())
assert sim['proposed_insert_operations']==27 and sim['database_writes']==0 and sim['staging'] is False
presence=json.loads((R/'per_target_archive_presence.json').read_text())
assert len(presence['targets'])==29
assert presence['archive_presence_counts']=={'loucka_reconstruction':0,'pocasi-loucka.eu':0,'pocasi-loucka.eu_GW1000':0,'pocasi-loucka.eu_old':0,'old_weewx':29,'weewx_WH1080':29}
with (R/'review_required_candidate_decisions.csv').open(newline='') as f: review_rows=list(csv.DictReader(f))
assert {int(x['timestamp']) for x in review_rows}=={1582368000,1596384600}
sql=(R/'source_presence_independent_review.sql').read_text().upper()
assert sql.lstrip().startswith('-- READ-ONLY') and 'START TRANSACTION READ ONLY' in sql
assert not any(token in sql for token in ('INSERT ','UPDATE ','DELETE ','REPLACE '))
print('PASS: 27 active RESTORED inserts; 29 per-archive presences; 2 review holds; SQL read-only contract, 6 plateau exclusions, RH exclusions, manifest and offline simulation verified.')
