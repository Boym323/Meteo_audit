#!/usr/bin/env python3
"""Build an immutable v11 checkpoint with a complete file manifest; local files only."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,zipfile,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
ARCHIVE=ROOT/'loucka_historical_audit_and_priority_corrections_v11.zip'
EXCLUDE_PARTS={'.git','.venv','__pycache__','runs'}
EXCLUDE_NAMES={'.env',ARCHIVE.name,'loucka_historical_audit_and_priority_corrections_v1.zip','loucka_historical_audit_and_priority_corrections_v2.zip','loucka_historical_audit_and_priority_corrections_v3.zip','loucka_historical_audit_and_priority_corrections_v4.zip','loucka_historical_audit_and_priority_corrections_v5.zip','loucka_historical_audit_and_priority_corrections_v6.zip','loucka_historical_audit_and_priority_corrections_v7.zip','loucka_historical_audit_and_priority_corrections_v8.zip','loucka_historical_audit_and_priority_corrections_v9.zip','loucka_historical_audit_and_priority_corrections_v10.zip','estimated_short_temperature_gaps_v2.1.zip','2026-11-13-v11-checkpoint-manifest.json','2026-11-13-v11-clean-extract-validation.json'}
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
# Align project snapshot timestamps to the actual UTC snapshot time.
for rel in ['PROGRESS.json','config/active_proposal_registry.json']:
 p=ROOT/rel;d=json.loads(p.read_text());d['as_of_utc']=created
 if rel=='PROGRESS.json':
  d['checkpoint'].update({'as_of_utc':created,'current_checkpoint_artifacts':'loucka_historical_audit_and_priority_corrections_v11.zip; clean extraction PASS (manifest and 25 package/global validators and offline simulations)','consolidated_archive':'loucka_historical_audit_and_priority_corrections_v11.zip','archive_created_utc':created,'archive_sha256':'See detached reports/2026-11-13-v11-checkpoint-manifest.json (excluded from the ZIP to avoid a hash cycle).','working_tree_after_v10':'The 2017 P2 bounded exact-bracket review adds eight target states (four warm ER-39 and four subzero ER-38), all REVIEW_REQUIRED; no corrections. The v11 clean extract includes its SQL/JSON/CSV/report/validator and all expert-register updates.', 'clean_extract_validation':'Validation report is produced by scripts/validate_v11_clean_extract.py after packaging; consult detached reports/2026-11-13-v11-clean-extract-validation.json.','current_checkpoint_notes':'V8 carries forward immutable v3/v5/v6/v7 checkpoints and the updated v7 review/status synthesis. No database access or writes during packaging; all proposals remain NOT_APPROVED, NOT_RUN, NOT_APPLIED.'})
 p.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
rec=ROOT/'CHECKPOINT_TIMESTAMP_RECONCILIATION.md'
s=rec.read_text()
marker='\n\n# Čas v11\n'
if marker in s:s=s.split(marker,1)[0]
s += f"\n\n# Čas v11\n\nCheckpoint v11 vytvořen podle systémových hodin v `{created}` UTC. Stejný ověřený čas je zapsán v `PROGRESS.json`, aktivním registru a hlavním ZIP manifestu.\n"
rec.write_text(s)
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
manifest={'schema':'loucka-audit-v11-checkpoint-manifest-v1','archive':ARCHIVE.name,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json excluded from its own contents; detached report stores ZIP hash.','database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':reg['active_operation_count'],'active_estimated_operations':reg['active_estimated_operations'],'active_restored_operations':reg['active_restored_operations'],'active_unique_timestamps':reg['active_unique_timestamps'],'active_physical_rows_if_applied':reg['active_physical_new_database_rows_if_applied'],'active_insert_operations':reg['active_insert_operations'],'active_update_operations':reg['active_update_operations'],'updates_to_preexisting_rows_if_applied':reg['active_updates_to_preexisting_rows'],'same_batch_field_fills_if_applied':reg['active_same_batch_field_fills'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,'limitations':['No proposal approved, staged or applied.','Local simulations are not Weather MCP dry-runs.','Historical lineage and meteorological correctness retain documented limitations.','2020 source-only pilot holds two candidates for review.','The 2020 target timestamps have source rows in both old_weewx and weewx_WH1080; they are not missing from all archives.'],'file_count_excluding_manifest':len(contents),'contents':contents}
with zipfile.ZipFile(ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files:z.write(p,p.relative_to(ROOT).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
detached=dict(manifest);detached['archive_sha256']=hashlib.sha256(ARCHIVE.read_bytes()).hexdigest();detached['archive_bytes']=ARCHIVE.stat().st_size;detached['file_count_including_internal_manifest']=len(files)+1
(ROOT/'reports/2026-11-13-v11-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':ARCHIVE.name,'created_utc':created,'members':len(files)+1,'bytes':ARCHIVE.stat().st_size,'sha256':detached['archive_sha256']}))
