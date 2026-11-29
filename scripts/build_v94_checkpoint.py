#!/usr/bin/env python3
"""Build immutable v94 by overlaying current validated evidence on v93."""
import hashlib,json,re,zipfile
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
NAME='loucka_historical_audit_and_priority_corrections_v94.zip'; OUT=ROOT/NAME
PREV=ROOT/'loucka_historical_audit_and_priority_corrections_v93.zip'
PREV_SHA='9b276e3227c033993df2efd6a37a9ca1d79866bc9934fe7e3ab644cbea276ffd'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
reg=json.loads((ROOT/'config/active_proposal_registry.json').read_text())
prog=json.loads((ROOT/'PROGRESS.json').read_text())
counts={k:reg[k] for k in ('active_operation_count','active_restored_operations','active_estimated_operations','active_unique_timestamps','active_physical_new_database_rows_if_applied','active_update_operations')}
prog['as_of_utc']=created
c=prog['checkpoint']; c.update({'previous_checkpoint_archive':f'loucka_historical_audit_and_priority_corrections_v93.zip; sha256 {PREV_SHA}','archive_sha256':'Detached SHA-256 sidecar generated after archive finalization; not embedded to avoid self-reference.','as_of_utc':created,'consolidated_archive':NAME,'archive_created_utc':created,'clean_extract_validation':'PENDING_POST_BUILD','current_checkpoint_artifacts':NAME+'; MANIFEST.json; detached SHA-256; clean-extract validation record (post-build)','active_counts':{'operations':counts['active_operation_count'],'RESTORED':counts['active_restored_operations'],'ESTIMATED':counts['active_estimated_operations'],'unique_timestamps':counts['active_unique_timestamps'],'physical_inserts_if_applied':counts['active_physical_new_database_rows_if_applied'],'updates':counts['active_update_operations'],'approved':False,'actual_mcp_dry_run':'NOT_RUN','applied':False},'working_tree_after_checkpoint':'Added bounded READ-ONLY 2012 source-only nearest-slot review of 8,424 timestamps. All are off-grid and project onto occupied reconstruction slots; there are 8,421 unique slots and three collision groups. All exact source keys exist in eu_old; eight outTemp conflicts lack exact LuhaMet and adjacent rows. Cohort remains REVIEW_REQUIRED with zero proposals. Deterministic local validator passes. v93 embedded STATUS said 41 checks but its immutable clean-extract JSON records 40/40 PASS; this v94 corrects the current-facing count and retains an erratum report. Fixed 137/142 subtask denominator; active correction counts unchanged.'})
(ROOT/'PROGRESS.json').write_text(json.dumps(prog,ensure_ascii=False,indent=2)+'\n')
# Make current-facing v93 count unambiguous without altering archived v93.
sp=ROOT/'STATUS.md'; s=sp.read_text(); s=re.sub(r'Checkpoint v94 vytvořen[^\n]*',f'Checkpoint v94 snapshot vytvořen {created}; embedded PROGRESS má stav PENDING_POST_BUILD. Po sestavení se provádí oddělené čisté rozbalení a validace.',s,count=1); s=re.sub(r'41 deterministických kontrol PASS','40 deterministických kontrol PASS (oprava dřívějšího textového údaje 41)',s,count=1); sp.write_text(s)
for rel in ('MASTER_AUDIT_REPORT.md','CONSOLIDATED_CORRECTIONS_REPORT.md','NEXT_STEPS.md'):
 p=ROOT/rel; t=p.read_text()
 if rel=='NEXT_STEPS.md':
  t=re.sub(r'Checkpoint v93 vytvořen[^\n]*',f'Checkpoint v94 vytvářen {created}; clean-extract validation pending post-build. Pevný rozsah: 142 podúkolů; 137 ověřeno.',t,count=1)
 else: t+='\n\n2012 source-only nearest-slot review: 8,424/8,424 timestamps are off-grid; each has an occupied nearest reconstruction row; three projected-slot collisions and eight outTemp source/merged conflicts remain REVIEW_REQUIRED. No correction proposals. See `reports/2026-11-14-source-only-2012-nearest-slot-review.md`.\n'
 p.write_text(t)
# Append the 2012 review to STATUS with accurate verified times/decision.
s=sp.read_text(); s+='\n## Aktuální doplnění — source-only kohorta 2012\n\nRead-only analýza 8 424 zdrojových timestampů: všechny jsou mimo mřížku 300 s, všech 8 424 mají již obsazený nejbližší rekonstrukční slot (60–120 s); jde o 8 421 unikátních slotů a tři kolizní skupiny. Všech 8 424 klíčů existuje v `pocasi-loucka.eu_old`; osm hodnot outTemp je konfliktních proti sloučenému archivu, bez přesné LuhaMet pravdy a bez sousedních řádků. Klasifikace zůstává `TIMESTAMP_DUPLICATE_SUSPECTED_REVIEW_REQUIRED_WITH_SOURCE_CONFLICT_SUBSET`; nové návrhy 0. Lokální deterministická validace PASS; DB pouze SELECT, bez stagingu, dry-run či aplikace. Důkazní výstupy jsou v `reports/2026-11-14-source-only-2012-nearest-slot-review.md`.\n'
sp.write_text(s)
with zipfile.ZipFile(PREV) as z:
 old={n for n in z.namelist() if n!='MANIFEST.json' and not n.endswith('/')}
files=set(old)
for p in ROOT.rglob('*'):
 if not p.is_file(): continue
 rel=p.relative_to(ROOT).as_posix(); parts=Path(rel).parts
 if rel==NAME or re.match(r'loucka_historical_audit_and_priority_corrections_v\d+\.zip(\.sha256)?$',rel): continue
 if any(x in ('.git','.venv','__pycache__','runs','tmp') for x in parts) or rel=='.env' or rel.endswith(('.db','.sqlite','.sqlite3','.pyc')): continue
 files.add(rel)
manifest={'schema':'loucka-audit-checkpoint-v1','archive':NAME,'snapshot_created_utc':created,'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','database_access':'READ_ONLY SELECT; bounded 2012 source-only analysis','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,'main_report_count':18,'active_correction_operation_count':counts['active_operation_count'],'active_restored_operations':counts['active_restored_operations'],'active_estimated_operations':counts['active_estimated_operations'],'active_unique_timestamps':counts['active_unique_timestamps'],'active_physical_new_database_rows_if_applied':counts['active_physical_new_database_rows_if_applied'],'active_update_operations':counts['active_update_operations'],'approval':'NOT_APPROVED','actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED','clean_extract_validation':'PENDING_POST_BUILD','contents':[]}
with zipfile.ZipFile(PREV) as zin, zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as zout:
 for rel in sorted(files):
  if rel in old: data=(ROOT/rel).read_bytes() if (ROOT/rel).is_file() else zin.read(rel)
  else: data=(ROOT/rel).read_bytes()
  zout.writestr(rel,data); manifest['contents'].append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
 manifest['main_report_count']=json.loads((ROOT/'reports/required-report-inventory.json').read_text())['required_report_count']
 zout.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'archive':NAME,'created_utc':created,'manifest_entries':len(manifest['contents']),'bytes':OUT.stat().st_size,'sha256':hashlib.sha256(OUT.read_bytes()).hexdigest(),'counts':counts},indent=2))
