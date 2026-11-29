#!/usr/bin/env python3
import json
from pathlib import Path
p=Path(__file__).resolve().parent;o=json.loads((p/'corrections.json').read_text())
print(json.dumps({'simulation':'local in-memory proposal accounting only','operations':len(o),'physical_insert_rows':len({x['timestamp'] for x in o if x['operation']=='insert'}),'updates':0,'batches':1,'max_batch_size':len(o),'database_access':'NONE','database_writes':0,'staging':False,'application':'NOT_APPLIED'},indent=2))
