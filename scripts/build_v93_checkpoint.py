#!/usr/bin/env python3
"""Create the next immutable checkpoint, preserving v92 and all current evidence."""
import hashlib, json, re, zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
NAME='loucka_historical_audit_and_priority_corrections_v93.zip'
OUT=ROOT/NAME
PREV=ROOT/'loucka_historical_audit_and_priority_corrections_v92.zip'
PREV_SHA='ffa500bd48a24ac599de668b08cdd735416e52334dd550d8471d92f2b35a74b4'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
registry=json.loads((ROOT/'config/active_proposal_registry.json').read_text())
progress=json.loads((ROOT/'PROGRESS.json').read_text())
counts={k:registry[k] for k in ('active_operation_count','active_restored_operations','active_estimated_operations','active_unique_timestamps','active_physical_new_database_rows_if_applied','active_update_operations')}
progress['as_of_utc']=created
c=progress['checkpoint']
c.update({'previous_checkpoint_archive':f'loucka_historical_audit_and_priority_corrections_v92.zip; sha256 {PREV_SHA}',
          'archive_sha256':'Detached SHA-256 sidecar generated after archive finalization; not embedded to avoid self-reference.',
          'as_of_utc':created,'consolidated_archive':NAME,'archive_created_utc':created,
          'clean_extract_validation':'PENDING_POST_BUILD',
          'current_checkpoint_artifacts':NAME+'; MANIFEST.json; detached SHA-256; clean-extract validation record (post-build)',
          'active_counts':{'operations':counts['active_operation_count'],'RESTORED':counts['active_restored_operations'],'ESTIMATED':counts['active_estimated_operations'],'unique_timestamps':counts['active_unique_timestamps'],'physical_inserts_if_applied':counts['active_physical_new_database_rows_if_applied'],'updates':counts['active_update_operations'],'approved':False,'actual_mcp_dry_run':'NOT_RUN','applied':False},
          'working_tree_after_checkpoint':'v92 wind-anomaly review is retained. Added a bounded READ-ONLY 2010 source-only alignment review for 1,989 exact-copy targets: all off-grid, all nearest reconstruction slots occupied, 1,983 unique projected slots and six collision groups. Classified TIMESTAMP_DUPLICATE_SUSPECTED_REVIEW_REQUIRED; zero corrections. Artifacts and deterministic PASS are included. No subtask denominator or active correction count changed; post-build verification metadata will be recorded outside this immutable archive.'})
(ROOT/'PROGRESS.json').write_text(json.dumps(progress,ensure_ascii=False,indent=2)+'\n')

status=ROOT/'STATUS.md'; st=status.read_text()
st=re.sub(r'(# Stav auditu — aktualizováno )[0-9TZ:.-]+',r'\g<1>'+created,st,count=1)
st=re.sub(r'Aktuální ověřený konsolidovaný checkpoint je v92[^\n]*',
 f'Aktuální konsolidovaný checkpoint v93 byl vytvořen {created}; clean-extract ověření je po sestavení rozpracováno. v92 a starší checkpointy zůstávají zachovány jako neměnná historie.',st,count=1)
status.write_text(st)

# Keep current-facing summaries accurate without rewriting historical references.
for rel in ('MASTER_AUDIT_REPORT.md','CONSOLIDATED_CORRECTIONS_REPORT.md','NEXT_STEPS.md'):
 p=ROOT/rel; txt=p.read_text()
 if rel=='NEXT_STEPS.md':
  txt=re.sub(r'Ověřený checkpoint: v92; clean extraction PASS[^\n]*',f'Checkpoint v93 vytvořen {created}; clean-extract validation pending post-build. Pevný rozsah: 142 podúkolů; 137 ověřeno.',txt,count=1)
 else:
  txt += f'\n\nCheckpoint v93 (clean-extract ověření po sestavení): `{NAME}`, vytvořen {created}. Přidává cílenou epizodovou revizi větrné transformace 2020-08-20 až 2020-09-01; žádné nové korekce.\n'
 p.write_text(txt)

with zipfile.ZipFile(PREV) as zold:
 old_names=set(zold.namelist()); old_files={n for n in old_names if n!='MANIFEST.json' and not n.endswith('/')}
allowed=[]
for path in ROOT.rglob('*'):
 if not path.is_file(): continue
 rel=path.relative_to(ROOT).as_posix(); parts=Path(rel).parts
 if rel==NAME or (rel.startswith('loucka_historical_audit_and_priority_corrections_v') and rel.endswith('.zip')): continue
 if '.git' in parts or '.venv' in parts or '__pycache__' in parts or any(x.endswith('.pyc') for x in parts): continue
 if rel=='.env' or rel.endswith(('.sqlite','.sqlite3','.db')): continue
 if rel.startswith(('runs/','tmp/')): continue
 allowed.append(rel)
files=sorted(old_files|set(allowed))
manifest={'schema':'loucka-audit-checkpoint-v1','archive':NAME,'snapshot_created_utc':created,
 'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION',
 'database_access':'READ_ONLY SELECT; bounded 2020 wind-anomaly review from Weather MCP',
 'database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,
 'protected_2021_diagnostics_only':True,'main_report_count':18,
 'active_correction_operation_count':counts['active_operation_count'],
 'active_restored_operations':counts['active_restored_operations'],
 'active_estimated_operations':counts['active_estimated_operations'],
 'active_unique_timestamps':counts['active_unique_timestamps'],
 'active_physical_new_database_rows_if_applied':counts['active_physical_new_database_rows_if_applied'],
 'active_update_operations':counts['active_update_operations'],'approval':'NOT_APPROVED',
 'actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED',
 'clean_extract_validation':'PENDING_POST_BUILD','contents':[]}
with zipfile.ZipFile(PREV) as zold, zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
 for rel in files:
  src=ROOT/rel
  if src.is_file(): data=src.read_bytes()
  elif rel in old_files: data=zold.read(rel)
  else: continue
  zout.writestr(rel,data); manifest['contents'].append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest['main_report_count']=json.loads((ROOT/'reports/required-report-inventory.json').read_text())['required_report_count']
 zout.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':str(OUT),'created_utc':created,'manifest_entries':len(manifest['contents']),'bytes':OUT.stat().st_size,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'active_counts':counts},indent=2))
