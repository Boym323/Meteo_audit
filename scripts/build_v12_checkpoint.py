#!/usr/bin/env python3
"""Build an immutable v12 checkpoint with a complete file manifest; local files only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,zipfile,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/'loucka_historical_audit_and_priority_corrections_v12.zip'
EXCLUDE_PARTS={'.git','.venv','__pycache__','runs'}
EXCLUDE_NAMES={'.env',ARCHIVE.name,'loucka_historical_audit_and_priority_corrections_v1.zip','loucka_historical_audit_and_priority_corrections_v2.zip','loucka_historical_audit_and_priority_corrections_v3.zip','loucka_historical_audit_and_priority_corrections_v4.zip','loucka_historical_audit_and_priority_corrections_v5.zip','loucka_historical_audit_and_priority_corrections_v6.zip','loucka_historical_audit_and_priority_corrections_v7.zip','loucka_historical_audit_and_priority_corrections_v8.zip','loucka_historical_audit_and_priority_corrections_v9.zip','loucka_historical_audit_and_priority_corrections_v10.zip','loucka_historical_audit_and_priority_corrections_v11.zip','estimated_short_temperature_gaps_v2.1.zip','2026-11-13-v12-checkpoint-manifest.json','2026-11-13-v12-clean-extract-validation.json'}
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
# Align project snapshot timestamps to the actual UTC snapshot time.
for rel in ['PROGRESS.json','config/active_proposal_registry.json']:
 p=ROOT/rel;d=json.loads(p.read_text());d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'current_checkpoint_artifacts':'loucka_historical_audit_and_priority_corrections_v12.zip; post-package clean-extract validation result is detached','consolidated_archive':'loucka_historical_audit_and_priority_corrections_v12.zip','archive_created_utc':created,'archive_sha256':'See detached reports/2026-11-13-v12-checkpoint-manifest.json (excluded from the ZIP to avoid a hash cycle).','working_tree_after_v11':d['checkpoint'].get('working_tree_after_v11','')+' V12 includes the bounded rain-stage closure review (E5 COMPLETED_WITH_LIMITATIONS; E4 BLOCKED only on historical instrument semantics), plus 16 additional 2017 RH targets reviewed under ER-39. All 24 source/target temperature cohort cases remain REVIEW_REQUIRED; active correction counts did not change. Rain validators and RH/expert-register validators pass locally. No DB writes, staging, actual MCP dry-run or publication.','clean_extract_validation':'Run scripts/validate_v12_clean_extract.py after packaging; the detached report records the verified result.','current_checkpoint_notes':'V12 consolidates the unchanged active proposal register, Stage E closure evidence, the 2017 RH residual review and all prior v11 content. It is an intermediate analytical checkpoint, not a full history reconstruction. Proposals remain NOT_APPROVED, actual MCP dry-run NOT_RUN, NOT_APPLIED.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
rec=ROOT/'CHECKPOINT_TIMESTAMP_RECONCILIATION.md'
s=rec.read_text()
marker='\n\n# Čas v12\n'
if marker in s:s=s.split(marker,1)[0]
s += f"\n\n# Čas v12\n\nCheckpoint v12 vytvořen podle systémových hodin v `{created}` UTC. Stejný ověřený čas je zapsán v `PROGRESS.json`, aktivním registru a hlavním ZIP manifestu.\n"
rec.write_text(s)
# Synchronize the human-readable status time and current immutable checkpoint pointer.
status=ROOT/'STATUS.md';ss=status.read_text()
ss=ss.replace('Checkpoint v11 je aktuální konsolidovaný snapshot','Checkpoint v12 je aktuální konsolidovaný snapshot')
ss=ss.replace('Checkpoint v11 zůstává neměnnou konsolidovanou historií','Checkpoint v11 a starší archivy zůstávají neměnnou konsolidovanou historií')
ss=ss.replace('V11 clean-extract výsledek je zaznamenán v odděleném validačním reportu.','V11 clean-extract výsledek zůstává v odděleném validačním reportu; v12 čisté rozbalení se ověřuje samostatně po vytvoření archivu.')
ss=ss.replace('Pracovní PROGRESS byl aktualizován `2026-11-13T20:41:34Z` podle ověřeného UTC času.',f'Pracovní snapshot v12 má ověřený čas `{created}` UTC.')
status.write_text(ss)
# Recompute the derived-impact artifact against the exact registry timestamp in this snapshot.
subprocess.run([sys.executable,str(ROOT/'scripts/build_active_derived_impact.py')],check=True,cwd=ROOT)
files=[]
for p in ROOT.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(ROOT)
 if any(part in EXCLUDE_PARTS for part in rel.parts) or p.name in EXCLUDE_NAMES:continue
 if p.suffix in {'.pyc','.pyo'} or (p.name.startswith('.') and p.name not in {'.env.example','.gitignore'}):continue
 files.append(p)
files.sort(key=lambda p:p.relative_to(ROOT).as_posix())
contents=[]
for p in files:
 b=p.read_bytes();contents.append({'path':p.relative_to(ROOT).as_posix(),'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()})
reg=json.loads((ROOT/'config/active_proposal_registry.json').read_text())
manifest={'schema':'loucka-audit-v12-checkpoint-manifest-v1','archive':ARCHIVE.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','Historical lineage and meteorological correctness retain documented limitations.','2020 source-only pilot holds two candidates for review.','The 2020 target timestamps have source rows in both old_weewx and weewx_WH1080; they are not missing from all archives.','Rain stage E5 is completed only with limitations; E4 rain correction semantics are blocked pending historical gauge/counter/driver evidence; no rain proposal was emitted.','The 2017 RH review adds 16 specific ER-39 review targets; all 24 reviewed source/target-temperature cases remain REVIEW_REQUIRED; no RH proposal was emitted.'],'file_count_excluding_manifest':len(contents),'contents':contents}
with zipfile.ZipFile(ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(ROOT).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached=dict(manifest);detached['archive_sha256']=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest();detached['archive_bytes']=ARCHIVE.stat().st_size;detached['file_count_including_internal_manifest']=len(files)+1
(ROOT/'reports/2026-11-13-v12-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':ARCHIVE.name,'created_utc':created,'members':len(files)+1,'bytes':ARCHIVE.stat().st_size,'sha256':detached['archive_sha256']}))
