#!/usr/bin/env python3
import json
from pathlib import Path
p=Path(__file__).resolve().parent
ops=json.loads((p/'corrections.json').read_text())
assert len(ops)==2 and all(o['operation']=='insert' and o['variable']=='outTemp' for o in ops)
print(json.dumps({'simulation':'local in-memory proposal accounting only','operations':2,'physical_insert_rows':2,'updates':0,'database_access':'NONE','database_writes':0,'staging':False,'application':'NOT_APPLIED'},indent=2))
