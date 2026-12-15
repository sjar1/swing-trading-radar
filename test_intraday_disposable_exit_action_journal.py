import unittest
from intraday_disposable_exit_action_journal import mark_action_unknown,ExitActionBlocked
SCHEMA="intraday_test_"+"a"*16
class Cursor:
    def __init__(self,db):self.db=db;self.rowcount=1
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,query,params):
        self.db.calls.append(query.as_string())
        if query.as_string().startswith("UPDATE "):
            self.db.state,self.db.version=params[0],params[1]
    def fetchone(self):return self.db.state,self.db.version
class DB:
    def __init__(self,state="cancel_ready"):self.state=state;self.version=0;self.calls=[]
    def transaction(self):return self
    def cursor(self):return Cursor(self)
    def __enter__(self):return self
    def __exit__(self,*a):return False
def call(db,**kw):
    args=dict(schema=SCHEMA,exit_id="intraday-exit",expected_version=0,action="cancel")
    args.update(kw)
    return mark_action_unknown(db,**args)
class ExitActionTests(unittest.TestCase):
    def test_cancel_marked_unknown(self):
        db=DB();r=call(db)
        self.assertEqual((db.state,db.version),("cancel_unknown",1))
        self.assertFalse(r["retry_broker_action"])
        self.assertEqual(r["broker_writes"],0)
    def test_close_marked_unknown(self):
        db=DB("close_ready");r=call(db,action="close")
        self.assertEqual((db.state,db.version),("close_unknown",1))
        self.assertFalse(r["retry_broker_action"])
    def test_cancel_replay_blocked(self):
        db=DB();call(db)
        with self.assertRaisesRegex(ExitActionBlocked,"missing_stale"):
            call(db)
    def test_close_replay_blocked(self):
        db=DB("close_ready");call(db,action="close")
        with self.assertRaises(ExitActionBlocked):
            call(db,action="close")
    def test_close_not_allowed_from_cancel_ready(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),action="close")
    def test_production_schema_blocked(self):
        db=DB()
        with self.assertRaisesRegex(ExitActionBlocked,"production_schema"):
            call(db,schema="intraday_paper")
        self.assertEqual(db.calls,[])
    def test_schema_injection_blocked(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),schema=SCHEMA+";DROP")
    def test_invalid_exit_id_blocked(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),exit_id="other")
    def test_invalid_action_blocked(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),action="submit")
    def test_bool_version_blocked(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),expected_version=True)
    def test_stale_version_blocked(self):
        with self.assertRaises(ExitActionBlocked):
            call(DB(),expected_version=1)
    def test_database_failure_blocked(self):
        class Broken(DB):
            def cursor(self):raise OSError("offline")
        with self.assertRaisesRegex(ExitActionBlocked,"exit_journal_database_failure"):
            call(Broken())
if __name__=="__main__":unittest.main()
