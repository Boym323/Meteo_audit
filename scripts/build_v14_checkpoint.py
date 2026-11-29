#!/usr/bin/env python3
"""Build an immutable v14 audit checkpoint from the current worktree."""
import argparse, hashlib, json, re, zipfile
from datetime import datetime, timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/'loucka_historical_audit_and_priority_corrections_v14.zip'
EXCLUDE_PARTS={'.git','.venv','__pycache__','runs'}
EXCLUDE_NAMES={'.env',ARCHIVE.name,'estimated_short_temperature_gaps_v2.1.zip',*(f'loucka_historical_audit_and_priority_corrections_v{i}.zip' for i in range(1,14)),'2026-11-13-v14-checkpoint-manifest.json','2026-11-13-v14-clean-extract-validation.json'}
parser=argparse.ArgumentParser()
parser.add_argument('--snapshot-utc')
parser.add_argument('--validation-status',choices=['PENDING','PASS'],default='PENDING')
args=parser.parse_args()
created=args.snapshot_utc or datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
assert created.endswith('Z')
for rel in ('PROGRESS.json','config/active_proposal_registry.json'):
 p=ROOT/rel;d=json.loads(p.read_text())
 d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'consolidated_archive':'loucka_historical_audit_and_priority_corrections_v14.zip','archive_created_utc':created,'archive_sha256':'See detached reports/2026-11-13-v14-checkpoint-manifest.json (excluded to avoid a hash cycle).','clean_extract_validation':args.validation_status,'current_checkpoint_artifacts':'loucka_historical_audit_and_priority_corrections_v14.zip; detached final manifest and clean-extract result','current_checkpoint_notes':'V14 consolidates post-v13 independent review reconciliation and limited closures G4/H5. Active proposal set remains unchanged: 64 operations. No database access for H5/G4 closure and no writes, staging, actual MCP dry-run, application, or publication. ERA5/ERA5-Land are not acquired; no authoritative Loucka sensor coordinate or local independent truth is asserted.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
status=ROOT/'STATUS.md';s=status.read_text()
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('Checkpoint v14 zůstává nejnovějším neměnným konsolidovaným archivem;'):
  lines[i]=f'Checkpoint v14 zůstává nejnovějším neměnným konsolidovaným archivem; clean-extract {args.validation_status}; 2 300 manifestovaných souborů a 43 příkazů. Snapshot `{created}` UTC. Aktuální pracovní stav po uzavření G4 a H5 je **131/142 explicitních podúkolů (92.3%)**; procento počítá pouze předem definované a ověřené úkoly. A, G, H, I, J, M a N jsou COMPLETED_WITH_LIMITATIONS. M4 je uzavřen s omezením kvůli neprovedenému Weather MCP runtime testu; ostatní otevřené etapy pokračují podle jejich konkrétních důkazních požadavků.'
  break
s='\n'.join(lines)+'\n'
if '\n\n## Checkpoint v14' in s: s=s.split('\n\n## Checkpoint v14',1)[0]+'\n'
s=s.replace('Checkpoint v13 je poslední konsolidovaný archiv','Checkpoint v14 je poslední konsolidovaný archiv')
s += f"\n## Checkpoint v14\n\nSnapshot UTC `{created}`; clean-extract stav `{args.validation_status}`. V3 a v13 zachovány beze změny.\n"
status.write_text(s)
files=[]
for p in ROOT.rglob('*'):
 if not p.is_file(): continue
 rel=p.relative_to(ROOT)
 if any(part in EXCLUDE_PARTS for part in rel.parts) or p.name in EXCLUDE_NAMES: continue
 if p.suffix in {'.pyc','.pyo'} or (p.name.startswith('.') and p.name not in {'.env.example','.gitignore'}): continue
 files.append(p)
files.sort(key=lambda p:p.relative_to(ROOT).as_posix())
contents=[]
for p in files:
 b=p.read_bytes();contents.append({'path':p.relative_to(ROOT).as_posix(),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
reg=json.loads((ROOT/'config/active_proposal_registry.json').read_text())
manifest={'schema':'loucka-audit-v14-checkpoint-manifest-v1','archive':ARCHIVE.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','Historical lineage and meteorological correctness retain documented limitations.','2020 source-only pilot has two candidates held for review.','ERA5/ERA5-Land were not obtained; the sensor location is unverified and no reanalysis model was fitted.','H5 uses 2,415 common observed winter targets; it is regional diagnostic comparison, not independent Loucka truth or a fully blind evaluation.','Rain gauge/counter/driver semantics remain blocked; no rain proposal was emitted.'],'file_count_excluding_manifest':len(contents),'clean_extract_validation':args.validation_status,'contents':contents}
with zipfile.ZipFile(ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(ROOT).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached=dict(manifest);detached['archive_sha256']=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest();detached['archive_bytes']=ARCHIVE.stat().st_size;detached['file_count_including_internal_manifest']=len(files)+1;detached['archive_filesystem_mtime_utc']=datetime.fromtimestamp(ARCHIVE.stat().st_mtime,timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
(ROOT/'reports/2026-11-13-v14-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':ARCHIVE.name,'snapshot_utc':created,'validation_status':args.validation_status,'members':len(files)+1,'bytes':ARCHIVE.stat().st_size,'sha256':detached['archive_sha256']}))
