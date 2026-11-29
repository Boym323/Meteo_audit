#!/usr/bin/env python3
"""Freeze current validated evidence as v96, based on immutable v95."""
import hashlib,json,re,zipfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; NAME='loucka_historical_audit_and_priority_corrections_v96.zip'; OUT=ROOT/NAME
PREV=ROOT/'loucka_historical_audit_and_priority_corrections_v95.zip'; PREV_SHA='0763e379f71e3d4b6412a173a69aad516cd2794b0f7c003e8ddc38025a535b54'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
reg=json.loads((ROOT/'config/active_proposal_registry.json').read_text()); prog=json.loads((ROOT/'PROGRESS.json').read_text())
keys=('active_operation_count','active_restored_operations','active_estimated_operations','active_unique_timestamps','active_physical_new_database_rows_if_applied','active_update_operations'); counts={k:reg[k] for k in keys}
prog['as_of_utc']=created;c=prog['checkpoint'];c.update({'previous_checkpoint_archive':f'loucka_historical_audit_and_priority_corrections_v95.zip; sha256 {PREV_SHA}','archive_sha256':'Detached SHA-256 sidecar generated after archive finalization; not embedded.','as_of_utc':created,'consolidated_archive':NAME,'archive_created_utc':created,'clean_extract_validation':'PENDING_POST_BUILD','clean_extract_verified_utc':None,'current_checkpoint_artifacts':NAME+'; MANIFEST.json; detached SHA-256; post-build validation report','active_counts':{'operations':counts[keys[0]],'RESTORED':counts[keys[1]],'ESTIMATED':counts[keys[2]],'unique_timestamps':counts[keys[3]],'physical_inserts_if_applied':counts[keys[4]],'updates':counts[keys[5]],'approved':False,'actual_mcp_dry_run':'NOT_RUN','applied':False},'working_tree_after_checkpoint':'Adds bounded READ-ONLY 2013 exact source-only alignment/cadence review: 2,025 source timestamps, three on-grid observations at 600-second cadence despite interval=5, 2,022 off-grid and 2,021 occupied nearest slots. The three grid-aligned source-only rows were already in the active RESTORED/MODERATE pilot (six ops), with one existing-row boundary fill; zero reconstruction_changes events at all four pilot times. Clarification adds no operations. Package and targeted validators pass. Current-facing status paragraphs were deduplicated. No subtask denominator or active correction count change.'})
(ROOT/'PROGRESS.json').write_text(json.dumps(prog,ensure_ascii=False,indent=2)+'\n')
sp=ROOT/'STATUS.md';s=sp.read_text();s=re.sub(r'^# Stav auditu — aktualizováno .*$',f'# Stav auditu — aktualizováno {created}',s,count=1);s=re.sub(r'(?:Aktuální )?checkpoint v\d+[^\n]*',f'Checkpoint v96 snapshot vytvořen {created}; embedded PROGRESS má stav PENDING_POST_BUILD. Po sestavení bude provedeno čisté rozbalení a validace.',s,count=1,flags=re.I);sp.write_text(s)
np=ROOT/'NEXT_STEPS.md';nt=np.read_text();nt=re.sub(r'^\*\*Aktualizováno .*?\*\*.*$',f'**Aktualizováno {created}.** Checkpoint v96 snapshot vytvořen; čisté rozbalení a validace budou provedeny po sestavení. Pevný rozsah: 142 podúkolů; 137 ověřeno.',nt,count=1,flags=re.M);np.write_text(nt)
with zipfile.ZipFile(PREV) as zold: old={n for n in zold.namelist() if n!='MANIFEST.json' and not n.endswith('/')}
files=set(old)
for p in ROOT.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(ROOT).as_posix();parts=Path(rel).parts
 if rel==NAME or re.match(r'loucka_historical_audit_and_priority_corrections_v\d+\.zip(\.sha256)?$',rel):continue
 if any(x in ('.git','.venv','__pycache__','runs','tmp') for x in parts) or rel=='.env' or rel.endswith(('.db','.sqlite','.sqlite3','.pyc')):continue
 files.add(rel)
manifest={'schema':'loucka-audit-checkpoint-v1','archive':NAME,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','database_access':'READ_ONLY SELECT; bounded 2013 source-only alignment review','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':counts[keys[0]],'active_restored_operations':counts[keys[1]],'active_estimated_operations':counts[keys[2]],'active_unique_timestamps':counts[keys[3]],'active_physical_new_database_rows_if_applied':counts[keys[4]],'active_update_operations':counts[keys[5]],'approval':'NOT_APPROVED','actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED','clean_extract_validation':'PENDING_POST_BUILD','contents':[]}
with zipfile.ZipFile(PREV) as zin,zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
 for rel in sorted(files):
  src=ROOT/rel; data=src.read_bytes() if src.is_file() else zin.read(rel)
  zout.writestr(rel,data);manifest['contents'].append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest['main_report_count']=json.loads((ROOT/'reports/required-report-inventory.json').read_text())['required_report_count'];zout.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':NAME,'created_utc':created,'manifest_entries':len(manifest['contents']),'bytes':OUT.stat().st_size,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'active_counts':counts},indent=2))
