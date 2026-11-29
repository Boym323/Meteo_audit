#!/usr/bin/env python3
"""Offline-only simulation; does not connect to Weather MCP or any database."""
import json
from pathlib import Path
R=Path(__file__).resolve().parent
ops=json.loads((R/'corrections.json').read_text())
state={}
for op in ops:
    key=op['timestamp']
    assert key not in state, f'duplicate row insert: {key}'
    assert op['operation']=='insert' and op['variable']=='outTemp'
    state[key]={'dateTime':key,'usUnits':op['us_units'],'interval':op['interval_minutes'],'outTemp':op['new_value']}
assert len(state)==27
assert all(set(row)=={'dateTime','usUnits','interval','outTemp'} for row in state.values())
expected=json.loads((R/'offline_simulation.json').read_text())
assert expected['simulated_rows_after']==len(state)
assert expected['only_outTemp_nonnull'] is True
print('PASS_LOCAL_SIMULATION_ONLY: 27 partial rows; outTemp only; no database connection.')
