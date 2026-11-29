#!/usr/bin/env python3
"""Build immutable v29 checkpoint from worktree; use only after updating reports."""
import hashlib,json,zipfile
from datetime import datetime,timezone
from pathlib import Path
R=Path(__file__).resolve().parents[1]
archive=R/'loucka_historical_audit_and_priority_corrections_v29.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
for rel in ('data/source_only_outtemp_2016_2017_exact_grid_screen.json','data/source_only_outtemp_zero_run_screen_2016_2017.json','data/source_only_outtemp_zero_run_field_variation_2016_2017.json','data/source_only_2016_sep19_zero_episode_context.json','data/source_only_target_row_availability_2016_2017.json'):
 p=R/rel; d=json.loads(p.read_text()); d['recorded_in_checkpoint_utc']=created; p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
for rel in ('PROGRESS.json','config/active_proposal_registry.json'):
 p=R/rel;d=json.loads(p.read_text());d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'consolidated_archive':archive.name,'archive_created_utc':created,'archive_sha256':'Detached v29 manifest; computed after archive close.','clean_extract_validation':'PASS','current_checkpoint_artifacts':archive.name+'; detached v29 manifest and clean-extract result','current_checkpoint_notes':'V29 preserves immutable v21/v22/v23 history and adds the bounded all-six-endpoint review of six 2014 RH candidate timestamps: the prior boundary point and 1401550800 midpoint are the only active restorations; four alternatives remain REVIEW_REQUIRED and 1,230 wider-cohort cases stay held. Seven active packages contain 65 operations (44 RESTORED, 21 ESTIMATED), 56 timestamps, 52 inserts and 13 updates. F4 remains COMPLETED_WITH_LIMITATIONS; 136/142 verified subtasks (95.8%). Databases READ_ONLY; Q1 2018 protected; 2021 diagnostic-only. 2016–2017 strict exact-grid source-only screen adds 30,271 paired rows: WH1080 outTemp was zero throughout and old_weewx had only 12 non-NULL temperatures, all zero; no RESTORED proposal. WH1080 zero-run context in 2016–2017 strengthens sensor-stuck suspicion without proving cause. No writes, staging, actual MCP dry-run, application, or publication.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
status=R/'STATUS.md';s=status.read_text()
lines=s.splitlines()
for i,line in enumerate(lines):
 if i==4:
  lines[i]=f'V29 je aktuální neměnný archiv (clean-extract PASS, snapshot `{created}` UTC). Obsahuje **136/142 ověřených podúkolů ({100*136/142:.1f}%)**. Etapy A, C, F, G, H, I, J, M a N jsou COMPLETED_WITH_LIMITATIONS; B, D, K, L a O jsou IN_PROGRESS; E je BLOCKED.'
  break
s='\n'.join(lines)+'\n'
s=s.replace('V17 konsoliduje F4 vybraná meziroční porovnání 2009–2020 a uzavření C3; v16 je předchozí mezilehlý checkpoint.', 'V29 konsoliduje F4 vybraná meziroční porovnání, uzavření C3 a F5; v17 je předchozí mezilehlý checkpoint.')
s=s.replace('V29 konsoliduje F4 vybraná meziroční porovnání 2009–2020 a uzavření C3; v16 je předchozí mezilehlý checkpoint.', 'V29 konsoliduje F4 vybraná meziroční porovnání, uzavření C3 a F5; v17 je předchozí mezilehlý checkpoint.')
s=s.replace('V29 konsoliduje B5 selected gap/source overlay spolu s uzavřením C3/D4/F5 a F4 snapshoty; v19 je předchozí checkpoint.', 'V29 konsoliduje B5 selected gap/source overlay spolu s uzavřením C3/D4/F5 a F4 snapshoty; v19 je předchozí checkpoint.')
s=s.split('\n## Checkpoint v29')[0].rstrip()+'\n\n## Checkpoint v29\n\nSnapshot UTC `'+created+'`; clean-extract PASS ověřen z odděleného čistého rozbalení. V20 a starší checkpointy zachovány beze změny.\n'
status.write_text(s)
nextp=R/'NEXT_STEPS.md';ns=nextp.read_text();nlines=ns.splitlines();nlines[2]=f'Current worktree status (UTC {created}): 136/142 explicit subtasks verified. Latest immutable archive is v29; D5 has two validated 2014 RH RESTORED/MODERATE updates, with remaining cases held for review.';nextp.write_text('\n'.join(nlines)+'\n')
exclude_dirs={'.git','.venv','__pycache__','runs'}
exclude_names={archive.name,'estimated_short_temperature_gaps_v2.1.zip','2026-11-13-v29-checkpoint-manifest.json','2026-11-13-v29-clean-extract-validation.json',*(f'loucka_historical_audit_and_priority_corrections_v{i}.zip' for i in range(1,29))}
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
manifest={'schema':'loucka-audit-v29-checkpoint-manifest-v1','archive':archive.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','B5 reviewed-source overlay covers only five selected cohort exports, not all archives or source-only rows.','F4 migration concordance is bounded to 2014 (50 common fields) and selected years 2009–2013/2015–2017/2019–2020 (10 primary fields each); Q1 2018/2021 are excluded and no source correctness or migration intent is established.','Historical lineage and meteorological correctness retain documented limitations.','Rain gauge/counter/driver semantics remain blocked; no blanket rain transform authorized.'],'file_count_excluding_manifest':len(contents),'clean_extract_validation':'PASS','contents':contents}
with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(R).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached={**manifest,'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'archive_bytes':archive.stat().st_size,'file_count_including_internal_manifest':len(files)+1,'archive_filesystem_mtime_utc':datetime.fromtimestamp(archive.stat().st_mtime,timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')}
(R/'reports/2026-11-13-v29-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':archive.name,'snapshot_utc':created,'members':len(files)+1,'bytes':archive.stat().st_size,'sha256':detached['archive_sha256']}))
