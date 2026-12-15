"""Offline tests for disposable durable attempt journal."""
import unittest
from intraday_disposable_attempt_journal import mark_unknown,AttemptJournalBlocked
SCHEMA="intraday_test_"+"a"*16
CID="intraday-offline"
class Cursor:
    def __init__(self,db):self.db=db;self.rowcount=1
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,query,params):
        self.db.calls.append(query.as_string())
        if query.as_string().startswith("UPDATE "):
            self.db.state="unknown";self.db.version=params[0]
    def fetchone(self):return (self.db.state,self.db.version)
class DB:
    def __init__(self):self.state="reserved";self.version=0;self.calls=[]
    def transaction(self):return self
    def cursor(self):return Cursor(self)
    def __enter__(self):return self
    def __exit__(self,*a):return False
class JournalTests(unittest.TestCase):
    def test_durable_mark_unknown(self):
        db=DB();self.assertTrue(mark_unknown(db,schema=SCHEMA,client_order_id=CID))
        self.assertEqual((db.state,db.version),("unknown",1))
        self.assertEqual(len(db.calls),2)
    def test_replay_blocks(self):
        db=DB();mark_unknown(db,schema=SCHEMA,client_order_id=CID)
        with self.assertRaisesRegex(AttemptJournalBlocked,"missing_stale"):
            mark_unknown(db,schema=SCHEMA,client_order_id=CID)
    def test_production_schema_blocks_before_database(self):
        db=DB()
        with self.assertRaisesRegex(AttemptJournalBlocked,"production_schema"):
            mark_unknown(db,schema="intraday_paper",client_order_id=CID)
        self.assertEqual(db.calls,[])
    def test_schema_injection_blocks(self):
        with self.assertRaises(AttemptJournalBlocked):
            mark_unknown(DB(),schema=SCHEMA+";DROP",client_order_id=CID)
    def test_invalid_client_blocks(self):
        with self.assertRaises(AttemptJournalBlocked):
            mark_unknown(DB(),schema=SCHEMA,client_order_id="other")
    def test_bool_version_blocks(self):
        with self.assertRaises(AttemptJournalBlocked):
            mark_unknown(DB(),schema=SCHEMA,client_order_id=CID,expected_version=True)
    def test_stale_version_blocks(self):
        with self.assertRaises(AttemptJournalBlocked):
            mark_unknown(DB(),schema=SCHEMA,client_order_id=CID,expected_version=1)
    def test_database_failure_blocks(self):
        class Broken(DB):
            def cursor(self):raise OSError("offline")
        with self.assertRaisesRegex(AttemptJournalBlocked,"database_write_failed"):
            mark_unknown(Broken(),schema=SCHEMA,client_order_id=CID)
if __name__=="__main__":unittest.main()
