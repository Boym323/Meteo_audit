#!/usr/bin/env python3
"""Build package SHA-256/size manifest. Manifest intentionally does not hash itself."""
import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
files=[]
for p in sorted(x for x in R.rglob('*') if x.is_file() and x.name!='manifest.json'):
    b=p.read_bytes()
    files.append({'path':p.relative_to(R).as_posix(),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
obj={'schema':'meteo-proposal-package-manifest-v1','package_id':'restored-source-only-2020-isolated-outtemp-v1','operation_count':len(json.loads((R/'corrections.json').read_text())),'database_writes':0,'files':files}
(R/'manifest.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
print(f'manifest entries: {len(files)}')
