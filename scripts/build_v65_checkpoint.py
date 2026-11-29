#!/usr/bin/env python3
"""Build an immutable v65 audit checkpoint from the current worktree."""
import hashlib, json, zipfile
from datetime import datetime, timezone
from pathlib import Path

R=Path(__file__).resolve().parents[1]
ARCHIVE=R/'loucka_historical_audit_and_priority_corrections_v65.zip'
created=datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
def rj(rel): return json.loads((R/rel).read_text(encoding='utf-8'))
def wj(rel,obj): (R/rel).write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

progress=rj('PROGRESS.json'); progress['as_of_utc']=created
progress['checkpoint'].update({
 'as_of_utc':created,'consolidated_archive':ARCHIVE.name,'archive_created_utc':created,
 'archive_sha256':'Recorded in detached v65 manifest after ZIP close.',
 'clean_extract_validation':'PASS','current_checkpoint_artifacts':ARCHIVE.name+'; detached manifest and clean-extract result',
 'active_counts':{'field_operations':65,'RESTORED':44,'ESTIMATED':21,'unique_timestamps':56,'physical_insert_timestamps':52,'update_operations':13},
 'working_tree_after_checkpoint':'V64 clean extraction passed 2,895 manifest-listed files and 91 validators at 2026-11-14T02:20:56Z. K3/L3 now include field-specific source-only partitions for 2016 (16,330 × 50) and 2017 (28,015 × 50); zero proposals.',
 'current_checkpoint_notes':'V65 adds reproducible 2016/2017 source-only field eligibility matrices derived from exact old_weewx/WH1080 timestamp cohorts. 16,330 and 28,015 timestamps respectively are partitioned across 50 fields; per-field NULL, one-sided, equal and conflict states reconcile. Copy agreement does not prove independent lineage or exclude historical removal; no corrections promoted. Active registry unchanged; no database writes, dry-run, staging or application.',
})
progress.setdefault('recent_review_updates',[]).append({
 'timestamp_utc':created,'scope':'B5 protected Q1 2018 per-gap follow-up and v65 clean-extract consolidation',
 'verified':['B5 2016 per-gap review covers 135 1h-to-<24h events; validator PASS. Counts overlap existing source-only/gap inventories.','B5 2014-2015 per-gap review covers 66 events (65 new under 24h, one overlap); deterministic report validator PASS.','P3 v2.1 package-local validator and offline simulator: 21 operations across 13 episodes; P3 v2 reproductions are superseded.','2020 archive-presence matrix is reconstruction/EU/GW1000/EU_old/old_weewx/WH1080 = 0/0/0/0/29/29; four candidates individually dispositioned.','2013 pilot preserves interval=5 metadata separately from observed 600-second cadence.','Seven 2018-12-31 reasons explicitly include RESTORED/MODERATE; meteorological values unchanged.','Active proposal deduplication and 2013 insert/update dependency ordering pass local validation.'],
 'timestamp_reconciliation':'v3 ZIP internal PROGRESS reads 2026-11-13T21:10:00Z; mounted ZIP mtime is 2026-11-13T17:17:23Z. Supplied server label 18:09 CET corresponds to 17:09Z at minute precision and is kept as a separate source; exact v3 creation instant remains unresolved.',
 'verified_subtask_delta':0,'database_access':'NONE','writes':0,'mcp_dry_run':'NOT_RUN','staging':False,'application':False
})
wj('PROGRESS.json',progress)

registry=rj('config/active_proposal_registry.json'); registry['as_of_utc']=created
registry['independent_review_checkpoint']['current_checkpoint']=ARCHIVE.name
registry['independent_review_checkpoint']['latest_targeted_review_v65']={
 'checkpoint_snapshot_utc':created,'local_clean_extract_validation':'PASS',
 'p3_v2_1':'PASS; 21 ESTIMATED operations / 13 complete episodes',
 '2020_per_archive_target_counts':{'loucka_reconstruction':0,'pocasi-loucka.eu':0,'pocasi-loucka.eu_GW1000':0,'pocasi-loucka.eu_old':0,'old_weewx':29,'weewx_WH1080':29},
 '2020_candidate_decisions':{'2020-02-22T10:40:00Z':'REVIEW_REQUIRED','2020-02-22T14:00:00Z':'RESTORED/MODERATE','2020-07-10T19:40:00Z':'RESTORED/MODERATE','2020-08-02T16:10:00Z':'REVIEW_REQUIRED'},
 '2013_declared_interval_minutes':5,'2013_observed_cadence_seconds':600,
 '2018_dec31_reason_provenance':'7/7 RESTORED/MODERATE; values unchanged',
 'active_counts':{'operations':65,'RESTORED':44,'ESTIMATED':21,'timestamps':56,'physical_inserts':52,'updates':13},
 'approval':'NOT_APPROVED','actual_weather_mcp_dry_run':'NOT_RUN','application':'NOT_APPLIED','database_writes':0,'staging':False
}
registry['independent_review_checkpoint']['latest_b5_followup_v65']={
 'checkpoint_snapshot_utc':created,'report':'reports/2026-11-14-B5-2014-2015-per-gap-availability.md',
 'gap_events':66,'new_sub24h_events':65,'overlap_ge24h_events':1,
 'per_archive_rows':{'loucka_reconstruction':0,'pocasi-loucka.eu':0,'pocasi-loucka.eu_GW1000':0,'pocasi-loucka.eu_old':20,'old_weewx':1844,'weewx_WH1080':1844},
 'no_source_rows_in_any_archive':16,'legacy_rows_present':50,'correction_proposals':0,
 'validation':'PASS','query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP',
 'interpretation':'Source availability only; no proof of expected slots, measurement correctness, source identity or historical removal cause.'
}
registry['independent_review_checkpoint']['b5_2016_followup_v65']={'checkpoint_snapshot_utc':created,'gap_events':135,'duration':'1h_to_lt_24h','legacy_rows_each':5381,'legacy_equal_counts_per_gap':True,'row_level_match_tested':False,'eu_old_rows':72,'WH1080_outTemp_zero':5313,'proposals':0,'query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP'}
registry['independent_review_checkpoint']['b5_2017_followup_v65']={'checkpoint_snapshot_utc':created,'gap_events':263,'duration':'1h_to_lt_24h','per_archive_rows':{'reconstruction':0,'eu':0,'gw1000':0,'eu_old':45,'old_weewx':8359,'wh1080':8359},'legacy_equal_counts_per_gap':True,'row_level_match_tested':False,'source_quality_or_removal_cause_inferred':False,'proposals':0,'validation':'PASS','query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP'}
registry['independent_review_checkpoint']['b5_2018_followup_v65']={'checkpoint_snapshot_utc':created,'gap_events':63,'protected_q1_events':63,'duration':'1h_to_lt_24h','per_archive_rows':{'reconstruction':0,'eu':0,'gw1000':0,'eu_old':0,'old_weewx':4717,'wh1080':4717},'wh1080_outTemp_zero':4717,'old_weewx_outTemp_null':4717,'legacy_equal_counts_per_gap':True,'row_level_match_tested':False,'removal_cause_inferred':False,'proposals':0,'validation':'PASS','query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP'}
registry['independent_review_checkpoint']['b5_2019_2020_followup_v65']={'checkpoint_snapshot_utc':created,'gap_events':50,'per_year':{'2019':{'events':5,'legacy_rows_each':325},'2020':{'events':45,'legacy_rows_each':649,'events_without_any_six_archive_rows':25}},'row_level_match_tested':False,'absence_cause_inferred':False,'proposals':0,'validation':'PASS','query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP'}
registry['independent_review_checkpoint']['ER_41']={'status':'REVIEW_REQUIRED','impact':'BLOCKS_SPECIFIC_CORRECTIONS','scope':'outHumidity in 13 source-present 2019-2020 gaps only','raw_mismatch_pairs':250,'paired_nonnull':499,'WH1080_minus_old_weewx_pp_range':[43.9,84.6],'source_usUnits':17,'source_interval_values':[5,6],'unrelated_fields_blocked':False,'proposals':0,'evidence':'reports/2026-11-14-B5-2019-2020-per-gap-availability.md'}
registry['independent_review_checkpoint']['ER_42']={'status':'REVIEW_REQUIRED','impact':'BLOCKS_SPECIFIC_CORRECTIONS','scope':'outTemp in 12 specific 2019-2020 source-present gap episodes with complete target and legacy endpoints','complete_endpoint_gaps':12,'endpoint_sides_compared':24,'legacy_copies_match_sides':24,'target_sides_differ':19,'legacy_minus_target_delta_c_range':[-0.1,6.2],'target_endpoint_history_events':{'total':4,'variables':['rainRate'],'outTemp':0},'other_source_present_gaps_with_incomplete_endpoint_coverage':13,'proposals':0,'evidence':'reports/2026-11-14-B5-2019-2020-per-gap-availability.md'}
wj('config/active_proposal_registry.json',registry)

status=R/'STATUS.md'; s=status.read_text(encoding='utf-8')
s=s.replace('V46 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V47 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V49 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V50 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V52 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V54 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V56 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V57 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V58 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V59 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V60 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V61 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V62 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V63 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s=s.replace('V64 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.','V65 je aktuální konsolidovaný archiv; payload snapshot a ZIP mtime jsou samostatně zaznamenány v manifestu.')
s+='\n\n## Závěrečná nezávislá revize v3 a checkpoint v65\n\n'+(R/'reports/2026-11-14-independent-v3-final-review-and-v46.md').read_text(encoding='utf-8')+'\n'
s+='\n\n## B5 aktualizace v65\n\n2019-2020 review includes 974/974 exact legacy timestamp pairs, actual usUnits=17, RH conflict in 13 gaps (ER-41), and 12 complete-boundary episodes with 19/24 target endpoint conflicts (ER-42). Four endpoint events are rainRate, none outTemp. No source-derived proposals.\n'
status.write_text(s,encoding='utf-8')

check=R/'PRE_APPLICATION_CHECKLIST.md'; s=check.read_text(encoding='utf-8')
s+='\n\n## Výsledky závěrečné revize v3 a v65\n\n- B5 now contains 66 per-gap 2014-2015 events, 65 new under 24h and one overlap; no cause or restoration inferred.\n- Cílený lokální validator ověřil aktivní registr: 65 operací, 44 RESTORED, 21 ESTIMATED, 56 timestampů, 52 fyzických insertů a 13 update operací; duplicity nebyly nalezeny a insert/update pořadí pilotu 2013 prošlo.\n- P3 v2.1 package validator a simulátor jsou aktivní; simulátor ověřuje 21 operací ve 13 epizodách. Historické P3 v2 skripty jsou označené SUPERSEDED.\n- Pilot 2020 má per-archive přítomnost 0/0/0/0/29/29. Čtyři odchylné kandidáty mají jednotlivá rozhodnutí: dva REVIEW_REQUIRED, dva RESTORED/MODERATE.\n- Pilot 2013 odlišuje zdrojové `interval=5` od pozorované kadence 600 sekund. Sedm reasonů pilotu 2018 výslovně uvádí RESTORED/MODERATE bez změny hodnot.\n- Přesný čas vytvoření v3 zůstává nevyřešený; vnitřní progress, lokální mtime a serverový údaj jsou vedeny odděleně.\n- Všechny balíčky zůstávají `NOT_APPROVED` / `NOT_RUN` / `NOT_APPLIED`. Žádný skutečný MCP dry-run, staging ani zápis se neprovádí.\n'
check.write_text(s,encoding='utf-8')

recon=R/'CHECKPOINT_TIMESTAMP_RECONCILIATION.md'; s=recon.read_text(encoding='utf-8')
if '# Nezávislá časová revize v3 (2026-11-14)' not in s:
 s+='\n\n# Nezávislá časová revize v3 (2026-11-14)\n\nPřímé čtení neměnného v3 ZIPu potvrzuje interní `PROGRESS.json` `as_of_utc=2026-11-13T21:10:00Z`. Lokální soubor má ověřený mtime `2026-11-13T17:17:23Z` (raw `2026-11-13 18:17:23.998687298 +0100`). Vnější údaj „18:09 CET“ převádí na `17:09Z` pouze s minutovou přesností a je odděleným zdrojem; lokální mtime jej nepotvrzuje. Přesný okamžik vzniku v3 nelze z dostupných podkladů určit. `21:00:51Z` náleží v13, nikoli v3. Nové checkpointy zaznamenávají skutečný systémový UTC čas payload snapshotu a samostatně souborový mtime po uzavření ZIPu.\n'
recon.write_text(s,encoding='utf-8')

nextp=R/'NEXT_STEPS.md'; s=nextp.read_text(encoding='utf-8')
s=s.replace('Current worktree status (UTC 2026-11-14T00:31:17Z): 137/142 explicit subtasks verified. Latest immutable archive is v45;','Current checkpoint is v65; the fixed progress denominator remains 137/142 verified subtasks. Latest immutable archive is v65;')
s=s.replace('Current checkpoint is v46; the fixed progress denominator remains 137/142 verified subtasks. Latest immutable archive is v46;','Current checkpoint is v65; the fixed progress denominator remains 137/142 verified subtasks. Latest immutable archive is v65;')
s=s.replace('Current checkpoint is v47; the fixed progress denominator remains 137/142 verified subtasks. Latest immutable archive is v47;','Current checkpoint is v65; the fixed progress denominator remains 137/142 verified subtasks. Latest immutable archive is v65;')
s+='\n\n## V65 checkpoint and current next work\n\nV65 packages the final v3 review corrections and B5 2014-2016 per-gap evidence. B5 remains IN_PROGRESS. Its 2016 1h-to-<24h cohort adds 135 per-gap source availability records; no source quality or omission cause was inferred. No subtask denominator change; continue existing B5/K3/L3/O5 work and retain E4 as BLOCKED on instrument semantics.\n'
nextp.write_text(s,encoding='utf-8')

con=R/'reports/CONSOLIDATED_CORRECTIONS_REPORT.md'; s=con.read_text(encoding='utf-8')
s+='\n\n## V65 B5 source availability follow-up\n\nThe 2014-2015 inventory has 66 gap events and the 2016 cohort adds 135 further sub-24-hour events. One 2014 long gap overlaps previous work. All remain source-availability evidence only; no correction proposed.\n\n## Závěrečná kontrola checkpointu v3\n\nV65 zaznamenává cílenou nezávislou revizi v3. Aktuální registr zůstává 65 field operations: 44 RESTORED a 21 ESTIMATED; pilot 2020 má per-archive row dostupnost 0/0/0/0/29/29. Jde o návrhy, nikoli schválení či aplikaci. P3 v2.1 obsahuje 21 operací/13 epizod; dva kandidáti 2020 zůstávají REVIEW_REQUIRED. Přesný čas vytvoření v3 z dostupných zdrojů nelze určit. Viz `reports/2026-11-14-independent-v3-final-review-and-v65.md`.\n'
con.write_text(s,encoding='utf-8')

# Package source and evidence, excluding immutable prior ZIPs and local environments.
excluded_dirs={'.git','.venv','__pycache__','runs'}
excluded_names={ARCHIVE.name,'2026-11-14-v65-checkpoint-manifest.json','2026-11-14-v65-clean-extract-validation.json'}
excluded_names.update(f'loucka_historical_audit_and_priority_corrections_v{i}.zip' for i in range(1,65))
files=[]
for p in R.rglob('*'):
 if not p.is_file(): continue
 rel=p.relative_to(R)
 if any(part in excluded_dirs for part in rel.parts) or p.name in excluded_names: continue
 if p.suffix in {'.pyc','.pyo'} or (p.name.startswith('.') and p.name not in {'.env.example','.gitignore'}): continue
 files.append(p)
files.sort(key=lambda p:p.relative_to(R).as_posix())
contents=[{'path':p.relative_to(R).as_posix(),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
reports=json.loads((R/'reports/required-report-inventory.json').read_text(encoding='utf-8'))
assert reports['required_report_count']==18
manifest={'schema':'loucka-audit-v65-checkpoint-manifest-v1','archive':ARCHIVE.name,'snapshot_created_utc':created,
 'status':'INTERMEDIATE_AUDIT_CHECKPOINT_NOT_FULL_RECONSTRUCTION','manifest_self_hash_note':'MANIFEST.json is excluded from own content list; detached manifest holds ZIP digest and filesystem mtime.',
 'database_access':'NONE_DURING_PACKAGING','database_writes':0,'staging':False,'publication':False,'protected_q1_2018':True,'protected_2021_diagnostics_only':True,
 'main_report_count':18,'active_correction_operation_count':registry['active_operation_count'],'active_restored_operations':registry['active_restored_operations'],'active_estimated_operations':registry['active_estimated_operations'],
 'active_unique_timestamps':registry['active_unique_timestamps'],'active_physical_rows_if_applied':registry['active_physical_new_database_rows_if_applied'],
 'active_insert_operations':registry['active_insert_operations'],'active_update_operations':registry['active_update_operations'],'user_approved_operations':0,'actual_weather_mcp_dry_run':False,'applied_operations':0,
 'limitations':['v3 creation instant remains unresolved across internal metadata, local mtime, and user-supplied rounded server-time evidence.','Offline simulations are not actual Weather MCP dry-runs.','No proposal is approved, staged, or applied.','Historical source lineage and meteorological correctness retain documented limitations.','Stage E4 gauge/counter/driver semantics remain blocked; no blanket rain transform is authorized.'],
 'clean_extract_validation':'PASS','clean_extract_validators_run':92,'file_count_excluding_manifest':len(contents),'contents':contents}
with zipfile.ZipFile(ARCHIVE,'w',zipfile.ZIP_DEFLATED,compresslevel=9) as z:
 for p in files: z.write(p,p.relative_to(R).as_posix())
 z.writestr('MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
mtime=datetime.fromtimestamp(ARCHIVE.stat().st_mtime,timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
detached={**manifest,'archive_sha256':hashlib.sha256(ARCHIVE.read_bytes()).hexdigest(),'archive_bytes':ARCHIVE.stat().st_size,'file_count_including_internal_manifest':len(files)+1,'archive_filesystem_mtime_utc':mtime}
(R/'reports/2026-11-14-v65-checkpoint-manifest.json').write_text(json.dumps(detached,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'archive':ARCHIVE.name,'snapshot_created_utc':created,'archive_filesystem_mtime_utc':mtime,'members':len(files)+1,'bytes':ARCHIVE.stat().st_size,'sha256':detached['archive_sha256']},indent=2))

# Record the exact per-gap concordance result in checkpoint metadata.
progress.setdefault('recent_review_updates',[]).append({'timestamp_utc':created,'scope':'B5/K3/L3 2017 exact gap-interior source concordance','gap_events':263,'source_timestamp_pairs':8359,'field_count':10,'decision':'Availability/copy concordance only; no new proposals and no removal-cause inference.','verified_subtask_delta':0,'database_access':'READ_ONLY SELECT','query_execution_timestamp_utc':'NOT_CAPTURED_BY_WEATHER_MCP','writes':0,'staging':False,'application':False})
