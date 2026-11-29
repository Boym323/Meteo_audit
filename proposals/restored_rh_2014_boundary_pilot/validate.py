#!/usr/bin/env python3
"""Deterministic local validator for the 2014 RH boundary proposal; no DB access."""
import csv,hashlib,json,math
from pathlib import Path
P=Path(__file__).resolve().parent; E=json.loads((P/'source_evidence.json').read_text()); C=json.loads((P/'corrections.json').read_text()); M=json.loads((P/'manifest.json').read_text())
assert E['timestamp']==1401297300 and E['timestamp_utc']=='2014-05-28T17:15:00Z'
assert E['classification']=='RESTORED' and E['confidence']=='MODERATE'
assert len(C)==1 and C[0]['operation']=='update' and C[0]['timestamp']==E['timestamp'] and C[0]['variable']=='outHumidity' and C[0]['new_value']==54 and C[0]['expected_old_value'] is None
assert 'RESTORED' in C[0]['reason'] and 'MODERATE' in C[0]['reason']
assert E['observed_archive_values']['loucka_reconstruction']['row_present'] is True and E['observed_archive_values']['loucka_reconstruction']['outHumidity'] is None
assert E['target_history']['outHumidity_change_events']==0
assert all(E['observed_archive_values'][k]['outHumidity']==54 for k in ('pocasi-loucka.eu_old','old_weewx','weewx_WH1080'))
assert all(E['observed_archive_values'][k]['outHumidity'] is None for k in ('loucka_reconstruction','pocasi-loucka.eu','pocasi-loucka.eu_GW1000'))
assert set(E['neighbor_context'][0]['outHumidity_by_archive'].values())=={53} and set(E['neighbor_context'][2]['outHumidity_by_archive'].values())=={55}
assert all(op['reason'].startswith('RESTORED; MODERATE') for op in C)
assert E['cohort_context_2014']['rows_with_eu_old_nonnull_RH']==1236 and E['cohort_context_2014']['old_wh_euold_RH_exact_agreement']==1236
assert E['cohort_context_2014']['longest_constant_candidate_runs'][0]['rows']==731
assert E['nonselected_field_conflict']['decision'].startswith('not proposed')
B=json.loads((P/'weather_mcp_batches.json').read_text());assert len(B)==1 and len(B[0]['operations'])==1 and B[0]['execution']=='NOT_RUN'
S=json.loads((P/'simulation.json').read_text());assert S['status']=='PASS_LOCAL_SIMULATION_ONLY' and S['other_fields_changed']==0 and S['database_writes']==0
with (P/'corrections.csv').open(newline='') as f: assert len(list(csv.DictReader(f)))==1
for x in M['files']:
 b=(P/x['path']).read_bytes();assert len(b)==x['bytes'] and hashlib.sha256(b).hexdigest()==x['sha256'],x['path']
print('PASS: source provenance, exact six-archive RH brackets, target NULL/history, one update, exclusions and manifest.')
