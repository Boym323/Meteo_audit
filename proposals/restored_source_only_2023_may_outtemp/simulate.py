#!/usr/bin/env python3
import argparse,json
from pathlib import Path
p=Path(__file__).resolve().parent
ops=json.loads((p/'corrections.json').read_text())
s={'simulation':'local in-memory proposal accounting only','operations':len(ops),'physical_insert_rows':sum(x['operation']=='insert' for x in ops),'updates':sum(x['operation']=='update' for x in ops),'other_variables_synthesized':0,'batches':4,'max_batch_size':50,'database_access':'NONE','database_writes':0,'staging':False,'application':'NOT_APPLIED'}
ap=argparse.ArgumentParser();ap.add_argument('--output');a=ap.parse_args()
if a.output:Path(a.output).write_text(json.dumps(s,indent=2)+'\n')
print(json.dumps(s,indent=2))
