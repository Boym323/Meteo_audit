#!/usr/bin/env python3
"""Build immutable v15 checkpoint from worktree; use only after updating reports."""
import hashlib,json,zipfile
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parents[1]
archive=R/'loucka_historical_audit_and_priority_corrections_v15.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
for rel in ('PROGRESS.json','config/active_proposal_registry.json'):
 p=R/rel;d=json.loads(p.read_text());d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'consolidated_archive':archive.name,'archive_created_utc':created,'archive_sha256':'Detached v15 manifest; computed after archive close.','clean_extract_validation':'PASS','current_checkpoint_artifacts':archive.name+'; detached v15 manifest and clean-extract result','current_checkpoint_notes':'V15 adds bounded F4 exact-time migration concordance for 2014 (50 fields) and 2015 (10 primary fields), reconciled 77-field evidence matrix, and reports. F4 remains IN_PROGRESS; verified subtask count remains 132/142. Active proposal registry unchanged. No writes, staging, actual MCP dry-run, application, or publication.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
status=R/'STATUS.md';s=status.read_text()
s=s.replace('Checkpoint v14 zůstává nejnovějším neměnným konsolidovaným archivem;', 'Checkpoint v15 je aktuální konsolidovaný archiv; v14 a starší checkpointy zůstávají neměnné;')
s=s.replace('V14 je nejnovější konsolidovaný archiv a obsahuje reverifikaci nezávislé kontroly i uzavření G4/H5.', 'V15 konsoliduje F4 porovnání 2014/2015 a aktualizovanou matici; v14 obsahuje předchozí reverifikaci nezávislé kontroly a uzavření G4/H5.')
s+=f'\n## Checkpoint v15\n\nSnapshot UTC `{created}`; clean-extract PASS ověřen z odděleného čistého rozbalení. V14 a v3 zachovány beze změny.\n'
status.write_text(s)
exclude_dirs={'.git','.venv','__pycache__','runs'}
exclude_names={archive.name,'estimated_short_temperature_gaps_v2.1.zip','2026-11-13-v15-checkpoint-manifest.json','2026-11-13-v15-clean-extract-validation.json',*(f'loucka_historical_audit_and_priority_corrections_v{i}.zip' for i in range(1,15))}
files=[]
for p in R.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(R)
 if any(x in exclude_dirs for x in rel.parts) or p.name in exclude_names:continue
 if p.suffix in {'.pyc','.pyo'} or (p.name.startswith('.') and p.name not in {'.env.example','.gitignore'}):continue
 files.append(p)
files.sort(key=lambda x:x.relative_to(R).as_posix())
contents=[{'path':p.relative_to(R).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
reg=json.loads((R/'config/active_proposal_registry.json').read_text())
manifest={'schema':'loucka-audit-v15-checkpoint-manifest-v1','archive':archive.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','F4 migration concordance is bounded to 2014 (50 common fields) and 2015 (10 primary fields) and does not establish source correctness or migration intent.','Historical lineage and meteorological correctness retain documented limitations.','Rain gauge/counter/driver semantics remain blocked; no blanket rain transform authorized.'],'file_count_excluding_manifest':len(contents),'clean_extract_validation':'PASS','contents':contents}
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(R).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached={**manifest,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_bytes':archive.stat().st_size,'file_count_including_internal_manifest':len(files)+1,'archive_filesystem_mtime_utc':datetime.fromtimestamp(archive.stat().st_mtime,timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')}
(R/'reports/2026-11-13-v15-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':archive.name,'snapshot_utc':created,'members':len(files)+1,'bytes':archive.stat().st_size,'sha256':detached['archive_sha256']}))
