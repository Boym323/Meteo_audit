import hashlib,json
from pathlib import Path
R=Path(__file__).resolve().parent
files=[]
for p in sorted(x for x in R.rglob('*') if x.is_file() and x.name!='manifest.json'):
 b=p.read_bytes();files.append({'path':str(p.relative_to(R)),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
out={'schema':'meteo-audit-package-manifest-v1','package_id':'restored_source_only_2019_may30_outtemp','classification':'proposal_only','database_access':'NONE','database_writes':0,'file_count':len(files),'files':files}
(R/'manifest.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print('manifested',len(files),'files')
