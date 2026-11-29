#!/usr/bin/env python3
"""Build v91 by preserving v90 history and overlaying the current reviewed workspace."""
import hashlib,json,zipfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NAME='loucka_historical_audit_and_priority_corrections_v91.zip'
OUT=ROOT/NAME
old=ROOT/'loucka_historical_audit_and_priority_corrections_v90.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
registry=json.loads((ROOT/'config/active_proposal_registry.json').read_text())
progress=json.loads((ROOT/'PROGRESS.json').read_text())
counts={k:registry[k] for k in ('active_operation_count','active_restored_operations','active_estimated_operations','active_unique_timestamps','active_physical_new_database_rows_if_applied','active_update_operations')}
progress['as_of_utc']=created
progress['checkpoint']['previous_checkpoint_archive']='loucka_historical_audit_and_priority_corrections_v90.zip; sha256 58ba3cb63b80e4181ce48df811d6c8365db5632d4f9ff81152b09701044e0ae7'
progress['checkpoint']['archive_sha256']='Detached SHA-256 sidecar generated after archive finalization; not embedded to avoid self-reference.'
progress['checkpoint'].update({'as_of_utc':created,'consolidated_archive':NAME,'archive_created_utc':created,'clean_extract_validation':'PENDING_POST_BUILD','current_checkpoint_artifacts':NAME+'; MANIFEST.json; clean-extract validator script','active_counts':{'operations':counts['active_operation_count'],'RESTORED':counts['active_restored_operations'],'ESTIMATED':counts['active_estimated_operations'],'unique_timestamps':counts['active_unique_timestamps'],'physical_inserts_if_applied':counts['active_physical_new_database_rows_if_applied'],'updates':counts['active_update_operations'],'approved':False,'actual_mcp_dry_run':'NOT_RUN','applied':False}})
progress['checkpoint']['working_tree_after_checkpoint']='Stage closeout metadata reconciled to defined subtask records; all ancillary follow-ups preserved in open_limitations. Current summary reconciliation is included in v91.'
(ROOT/'PROGRESS.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n')
status_path=ROOT/'STATUS.md'
status_text=status_path.read_text()
import re
status_text=re.sub(r'(# Stav auditu — aktualizováno )[^\n]+',lambda m:m.group(1)+created,status_text,count=1)
status_text=status_text.replace('Aktuální ověřený konsolidovaný checkpoint je v90: `loucka_historical_audit_and_priority_corrections_v90.zip`, vytvořen 2026-11-14T05:22:41Z a čistě rozbalen/ověřen 2026-11-14T05:22:52Z; SHA-256 `58ba3cb63b80e4181ce48df811d6c8365db5632d4f9ff81152b09701044e0ae7`. Obsahuje v88 a starší historii. Revize uzavření etap je v `reports/2026-11-14-stage-closeout-review-v88.md`; manifest, stage/subtask consistency a všech 36 deterministických validátorů/simulátorů prošly.','Aktuální ověřený konsolidovaný checkpoint je v91, vytvořen '+created+'; po sestavení následuje clean-extract validace. v90 a starší checkpointy zůstávají zachovány jako historie.')
status_path.write_text(status_text)
# Keep current-facing summaries aligned to this exact snapshot.
for summary_file in ['MASTER_AUDIT_REPORT.md','CONSOLIDATED_CORRECTIONS_REPORT.md','reports/MASTER_AUDIT_REPORT.md','reports/CONSOLIDATED_CORRECTIONS_REPORT.md','NEXT_STEPS.md']:
 q=ROOT/summary_file
 if not q.exists(): continue
 txt=q.read_text()
 txt=txt.replace('v90','v91').replace('v88 clean-extract validation','v90 clean-extract validation')
 txt=txt.replace('`loucka_historical_audit_and_priority_corrections_v91.zip` (clean-extract PASS)','`loucka_historical_audit_and_priority_corrections_v91.zip` (clean-extract validation pending at snapshot creation)')
 txt=txt.replace('Aktuální ověřený checkpoint: v91.','Plánovaný checkpoint: v91; clean-extract validation pending.')
 if summary_file.endswith('MASTER_AUDIT_REPORT.md') or summary_file.endswith('CONSOLIDATED_CORRECTIONS_REPORT.md'):
  txt=txt.replace('Stav k 2026-11-14T05:26:17Z UTC. Autoritativní počty pocházejí','Stav k '+created+' UTC. Autoritativní počty pocházejí')
 q.write_text(txt)
status_path.write_text(status_text)
with zipfile.ZipFile(old) as zold:
 old_names=set(zold.namelist());old_files={n for n in old_names if n!='MANIFEST.json' and not n.endswith('/')}
allowed=[]
for path in ROOT.rglob('*'):
 if not path.is_file():continue
 rel=path.relative_to(ROOT).as_posix();parts=Path(rel).parts
 if rel==NAME or (rel.startswith('loucka_historical_audit_and_priority_corrections_v') and rel.endswith('.zip')):continue
 if '.git' in parts or '.venv' in parts or '__pycache__' in parts or any(x.endswith('.pyc') for x in parts):continue
 if rel=='.env' or rel.endswith(('.sqlite','.sqlite3','.db')):continue
 if rel.startswith(('runs/','tmp/')):continue
 allowed.append(rel)
files=sorted(old_files|set(allowed))
manifest={'schema':'loucka-audit-checkpoint-v1','archive':NAME,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','database_access':'READ_ONLY SELECT; latest B5 availability work from frozen evidence','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':counts['active_operation_count'],'active_restored_operations':counts['active_restored_operations'],'active_estimated_operations':counts['active_estimated_operations'],'active_unique_timestamps':counts['active_unique_timestamps'],'active_physical_new_database_rows_if_applied':counts['active_physical_new_database_rows_if_applied'],'active_update_operations':counts['active_update_operations'],'approval':'NOT_APPROVED','actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED','clean_extract_validation':'PENDING_POST_BUILD','contents':[]}
with zipfile.ZipFile(old) as zold,zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
 for rel in files:
  src=ROOT/rel
  if src.is_file():data=src.read_bytes()
  elif rel in old_files:data=zold.read(rel)
  else:continue
  zout.writestr(rel,data);manifest['contents'].append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest['main_report_count']=json.loads((ROOT/'reports/required-report-inventory.json').read_text())['required_report_count']
 zout.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':str(OUT),'created_utc':created,'files':len(manifest['contents'])+1,'manifest_entries':len(manifest['contents']),'bytes':OUT.stat().st_size,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'counts':counts},indent=2))
