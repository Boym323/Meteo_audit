#!/usr/bin/env python3
import hashlib,json
from pathlib import Path
r=Path(__file__).resolve().parent
files=[]
for p in sorted(r.iterdir()):
 if p.is_file() and p.name!='manifest.json':
  b=p.read_bytes();files.append({'path':p.name,'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
(r/'manifest.json').write_text(json.dumps({'schema':'meteo-proposal-package-manifest-v1','package_id':'restored-source-only-2023-may-outtemp-v1','operation_count':190,'database_writes':0,'files':files},ensure_ascii=False,indent=2)+'\n')
print('manifest entries',len(files))
