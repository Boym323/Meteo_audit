import importlib.util
import json
import sqlite3
import tempfile
import unittest
import zlib
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "import_audit_evidence.py"
spec = importlib.util.spec_from_file_location("import_audit_evidence", SCRIPT)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class AuditImporterTests(unittest.TestCase):
    def test_canonical_hash_ignores_object_key_order(self):
        self.assertEqual(module.digest({"a": 1, "b": 2}), module.digest({"b": 2, "a": 1}))

    def test_migration_manifest_streams_operations_and_checks_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"manifest.jsonl"
            path.write_text("\n".join([
                json.dumps({"record_type":"manifest_metadata","expected_operation_count":1}),
                json.dumps({"record_type":"operation","operation_id":"x","final_status":"QUARANTINE"})
            ])+"\n")
            _,rows=module.parse_inputs("migration",path)
            self.assertEqual(list(rows),[("x",{"record_type":"operation","operation_id":"x","final_status":"QUARANTINE"})])

    def test_concordance_source_is_opened_read_only_and_decompressed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"c.sqlite"
            con=sqlite3.connect(path)
            con.execute("CREATE TABLE field_rollup(period,variable,target_nonnull,source_overlap,source_exact_match,source_conflict,no_source_overlap,recovered_source,source_matched,restored,corrected,estimated,conflicting_source,unclassified,unresolved,invalidated,original_verified,target_null_with_source_value)")
            con.execute("CREATE TABLE snapshot_meta(key,value)")
            con.execute("CREATE TABLE timestamp_evidence(dateTime,local_year,local_month,target_usUnits,target_interval,comparison_zlib,audit_zlib)")
            con.execute("INSERT INTO field_rollup VALUES('2020','rain',1,1,1,0,0,0,0,0,0,0,0,0,0,0,0,0)")
            con.execute("INSERT INTO snapshot_meta VALUES('schema','test')")
            con.execute("INSERT INTO timestamp_evidence VALUES(1,1970,'1970-01',16,5,?,?)",(zlib.compress(b'{"x":1}'),zlib.compress(b'{"state":"RESTORED"}')))
            con.commit();con.close()
            _,rows=module.parse_inputs("concordance",path)
            result=list(rows)
            self.assertEqual(len(result),3)
            evidence=result[-1][1]["evidence"]
            self.assertEqual(evidence["comparison"],{"x":1})
            self.assertEqual(evidence["audit"]["state"],"RESTORED")

    def test_readiness_preserves_each_output_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"r.json"
            path.write_text(json.dumps({"daily":[{"local_day":"2020-01-01","variable":"rain","readiness":"REVIEW"}],"monthly":[],"annual":[],"provenance":[],"missing_data":[],"publication_blockers":[],"reconstruction_recommendations":[]}))
            _,rows=module.parse_inputs("readiness",path)
            key,item=next(rows)
            self.assertEqual(key,"daily:2020-01-01:rain")
            self.assertEqual(item["metrics"]["readiness"],"REVIEW")

    def test_duplicate_key_hash_conflict_is_rejected(self):
        class Cursor:
            def __init__(self): self.sql=[]
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def executemany(self,sql,rows): self.sql.append((sql,rows))
            def execute(self,sql,params): self.params=params
            def fetchall(self): return [("operation-A",b"z"*32,"{}")]
        class Conn:
            def __init__(self): self.cur=Cursor()
            def cursor(self): return self.cur
        conn=Conn()
        row=(7,"operation-A",1,"rain","UPDATE","QUARANTINE",None,None,None,None,None,None,None,None,None,None,b"a"*32,"{}")
        with self.assertRaisesRegex(RuntimeError,"hash/content mismatch"):
            module.verify_batch(conn,"audit_migration_operation","import_id,operation_id",("operation_id",),[row],"migration")


if __name__=="__main__":
    unittest.main()
