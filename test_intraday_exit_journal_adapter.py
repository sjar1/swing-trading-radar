import unittest
from intraday_exit_journal_adapter import record,ExitJournalBlocked

class Cursor:
    rowcount=1
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,query,params):
        self.db.calls.append((str(query),params))
        # psycopg.sql.Composed stringifies as an object repr, not SQL text.\n        if query.as_string().lstrip().startswith("UPDATE "):
            self.db.state,self.db.version=params[0],params[1]
    def fetchone(self):return (self.db.state,self.db.version)

class Tx:
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*a):return False

class DB:
    def __init__(self):self.state="planned";self.version=0;self.calls=[]
    def transaction(self):return Tx(self)
    def cursor(self):return Cursor(self)

def kw(db):
    return dict(conn=db,schema="intraday_test_"+"a"*16,exit_id="intraday-test",
        expected_version=0,event="cancel_requested",open_orders=["o1"],
        position_qty="1",account_verified=True,snapshot_complete=True,
        owned_orders_verified=True)

class ExitJournalTests(unittest.TestCase):
    def test_persist_transition(self):
        db=DB();r=record(**kw(db))
        self.assertEqual((r["state"],r["version"]),("cancel_unknown",1))
        self.assertEqual(len(db.calls),3)
        self.assertFalse(r["execution_enabled"])
    def test_stale_replay_blocks(self):
        db=DB();x=kw(db);record(**x)
        self.assertEqual((db.state,db.version),("cancel_unknown",1))
        with self.assertRaises(ExitJournalBlocked):record(**x)
        self.assertEqual((db.state,db.version),("cancel_unknown",1))
    def test_production_schema_blocks_before_db(self):
        db=DB();x=kw(db);x["schema"]="intraday_paper"
        with self.assertRaises(ExitJournalBlocked):record(**x)
        self.assertEqual(db.calls,[])
    def test_bad_version_blocks(self):
        x=kw(DB());x["expected_version"]=-1
        with self.assertRaises(ExitJournalBlocked):record(**x)
    def test_bad_exit_id_blocks(self):
        x=kw(DB());x["exit_id"]="other"
        with self.assertRaises(ExitJournalBlocked):record(**x)
    def test_ambiguous_event_blocks_durably(self):
        x=kw(DB());x["event"]="uncertain"
        self.assertEqual(record(**x)["state"],"blocked")
    def test_invalid_evidence_blocks_durably(self):
        x=kw(DB());x["snapshot_complete"]=False
        self.assertEqual(record(**x)["state"],"blocked")
    def test_no_duplicate_terminal_transition(self):
        db=DB();db.state="blocked";x=kw(db)
        with self.assertRaises(ExitJournalBlocked):record(**x)
    def test_schema_injection_rejected(self):
        db=DB();x=kw(db);x["schema"]="intraday_test_"+"a"*16+";DROP"
        with self.assertRaises(ExitJournalBlocked):record(**x)
        self.assertEqual(db.calls,[])

if __name__=="__main__":unittest.main()
