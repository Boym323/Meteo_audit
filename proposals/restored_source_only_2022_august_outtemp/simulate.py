#!/usr/bin/env python3
import json
from pathlib import Path
r=Path(__file__).resolve().parent; ops=json.loads((r/'corrections.json').read_text())
sim={'simulation':'local in-memory accounting only','operations':len(ops),'physical_insert_rows':sum(o['operation']=='insert' for o in ops),'updates':sum(o['operation']=='update' for o in ops),'other_variables_synthesized':0,'database_access':'NONE','database_writes':0,'staging':False,'application':'NOT_APPLIED'}
print(json.dumps(sim,indent=2))
