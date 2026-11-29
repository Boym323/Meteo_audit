#!/usr/bin/env python3
"""Build v73 from v72's complete file set plus the current reviewed workspace."""
import hashlib,json,os,zipfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NAME='loucka_historical_audit_and_priority_corrections_v73.zip'
OUT=ROOT/NAME
old=ROOT/'loucka_historical_audit_and_priority_corrections_v72.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
# Update the checkpoint clock from the actual system UTC clock immediately before snapshot.
p=ROOT/'PROGRESS.json'; progress=json.loads(p.read_text());progress['as_of_utc']=created
progress['checkpoint']['as_of_utc']=created;progress['checkpoint']['archive_created_utc']=created
progress['checkpoint']['clean_extract_validation']='PENDING_CLEAN_EXTRACT'
progress['checkpoint']['consolidated_archive']=NAME
progress['checkpoint']['current_checkpoint_artifacts']=NAME+'; MANIFEST.json; detached clean-extract validation result'
p.write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n')
# Preserve all previous v72 members; overlay current workspace versions and include new ordinary project files.
with zipfile.ZipFile(old) as zold:
 old_names=set(zold.namelist())
 old_files={n for n in old_names if n!='MANIFEST.json' and not n.endswith('/')}
allowed=[]
for path in ROOT.rglob('*'):
 if not path.is_file(): continue
 rel=path.relative_to(ROOT).as_posix()
 parts=Path(rel).parts
 if rel==NAME or rel.startswith('loucka_historical_audit_and_priority_corrections_v') and rel.endswith('.zip'): continue
 if '.git' in parts or '.venv' in parts or '__pycache__' in parts or any(x.endswith('.pyc') for x in parts): continue
 if rel=='.env' or rel.endswith(('.sqlite','.sqlite3','.db')): continue
 if rel.startswith(('runs/','tmp/')): continue
 allowed.append(rel)
files=sorted(old_files|set(allowed))
manifest={'schema':'loucka-audit-checkpoint-v1','archive':NAME,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','database_access':'READ_ONLY SELECT for source-only scope reconciliation','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':65,'active_restored_operations':44,'active_estimated_operations':21,'active_unique_timestamps':56,'active_physical_new_database_rows_if_applied':52,'active_update_operations':13,'approval':'NOT_APPROVED','actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED','clean_extract_validation':'PENDING_CLEAN_EXTRACT','contents':[]}
with zipfile.ZipFile(old) as zold,zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
 for rel in files:
  src=ROOT/rel
  if src.is_file(): data=src.read_bytes()
  elif rel in old_files: data=zold.read(rel)
  else: continue
  zout.writestr(rel,data)
  manifest['contents'].append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest['main_report_count']=json.loads((ROOT/'reports/required-report-inventory.json').read_text())['required_report_count']
 zout.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':str(OUT),'created_utc':created,'files':len(manifest['contents'])+1,'manifest_entries':len(manifest['contents']),'bytes':OUT.stat().st_size,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest()},indent=2))
