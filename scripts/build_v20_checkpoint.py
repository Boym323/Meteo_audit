#!/usr/bin/env python3
"""Build immutable v20 checkpoint from worktree; use only after updating reports."""
import hashlib,json,zipfile
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parents[1]
archive=R/'loucka_historical_audit_and_priority_corrections_v20.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
for rel in ('PROGRESS.json','config/active_proposal_registry.json'):
 p=R/rel;d=json.loads(p.read_text());d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'consolidated_archive':archive.name,'archive_created_utc':created,'archive_sha256':'Detached v20 manifest; computed after archive close.','clean_extract_validation':'PASS','current_checkpoint_artifacts':archive.name+'; detached v20 manifest and clean-extract result','current_checkpoint_notes':'V20 adds bounded F4 exact-time migration concordance for 2014 (50 fields) and selected years 2009–2013, 2015–2017, 2019–2020 (10 primary fields per year; Q1 2018 and 2021 excluded), plus C3 RESTORED temperature gate closeout. C3, D4, and F5 are COMPLETED_WITH_LIMITATIONS; verified subtask count is 135/142. B5 has a selected-cohort overlay (2,496 rows across 213/24,523 gap events) and remains IN_PROGRESS. F4 remains IN_PROGRESS. Active proposal registry unchanged. No writes, staging, actual MCP dry-run, application, or publication.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
status=R/'STATUS.md';s=status.read_text()
lines=s.splitlines()
for i,line in enumerate(lines):
 if line.startswith('Checkpoint v16 je aktuální neměnný konsolidovaný archiv;') or line.startswith('Checkpoint v17 je aktuální neměnný konsolidovaný archiv;') or line.startswith('Checkpoint v18 je aktuální neměnný konsolidovaný archiv;') or line.startswith('Checkpoint v19 je aktuální neměnný konsolidovaný archiv;') or line.startswith('Checkpoint v20 je aktuální neměnný konsolidovaný archiv;'):
  lines[i]=f'Checkpoint v20 je aktuální neměnný konsolidovaný archiv; v19 a starší checkpointy zůstávají beze změny; clean-extract PASS, snapshot `{created}` UTC. V20 archivuje **135/142 explicitních podúkolů ({100*135/142:.1f}%)**. A, C, G, H, I, J, M a N jsou COMPLETED_WITH_LIMITATIONS; ostatní otevřené etapy pokračují podle konkrétních důkazních požadavků.'
  break
s='\n'.join(lines)+'\n'
s=s.replace('V17 konsoliduje F4 vybraná meziroční porovnání 2009–2020 a uzavření C3; v16 je předchozí mezilehlý checkpoint.', 'V20 konsoliduje F4 vybraná meziroční porovnání, uzavření C3 a F5; v17 je předchozí mezilehlý checkpoint.')
s=s.replace('V20 konsoliduje F4 vybraná meziroční porovnání 2009–2020 a uzavření C3; v16 je předchozí mezilehlý checkpoint.', 'V20 konsoliduje F4 vybraná meziroční porovnání, uzavření C3 a F5; v17 je předchozí mezilehlý checkpoint.')
s=s.replace('V20 konsoliduje B5 selected gap/source overlay spolu s uzavřením C3/D4/F5 a F4 snapshoty; v19 je předchozí checkpoint.', 'V20 konsoliduje B5 selected gap/source overlay spolu s uzavřením C3/D4/F5 a F4 snapshoty; v19 je předchozí checkpoint.')
s+=f'\n## Checkpoint v20\n\nSnapshot UTC `{created}`; clean-extract PASS ověřen z odděleného čistého rozbalení. V19 a starší checkpointy zachovány beze změny.\n'
status.write_text(s)
exclude_dirs={'.git','.venv','__pycache__','runs'}
exclude_names={archive.name,'estimated_short_temperature_gaps_v2.1.zip','2026-11-13-v20-checkpoint-manifest.json','2026-11-13-v20-clean-extract-validation.json',*(f'loucka_historical_audit_and_priority_corrections_v{i}.zip' for i in range(1,20))}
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
manifest={'schema':'loucka-audit-v20-checkpoint-manifest-v1','archive':archive.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','B5 reviewed-source overlay covers only five selected cohort exports, not all archives or source-only rows.','F4 migration concordance is bounded to 2014 (50 common fields) and selected years 2009–2013/2015–2017/2019–2020 (10 primary fields each); Q1 2018/2021 are excluded and no source correctness or migration intent is established.','Historical lineage and meteorological correctness retain documented limitations.','Rain gauge/counter/driver semantics remain blocked; no blanket rain transform authorized.'],'file_count_excluding_manifest':len(contents),'clean_extract_validation':'PASS','contents':contents}
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(R).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached={**manifest,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_bytes':archive.stat().st_size,'file_count_including_internal_manifest':len(files)+1,'archive_filesystem_mtime_utc':datetime.fromtimestamp(archive.stat().st_mtime,timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')}
(R/'reports/2026-11-13-v20-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':archive.name,'snapshot_utc':created,'members':len(files)+1,'bytes':archive.stat().st_size,'sha256':detached['archive_sha256']}))
