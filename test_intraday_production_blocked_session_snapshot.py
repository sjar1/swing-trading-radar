import unittest
from datetime import date
from intraday_production_blocked_session_snapshot import reconcile,ProductionSnapshotBlocked,PAPER
class Cursor:
    def __init__(self,db):self.db=db
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def execute(self,sql,params=None):
        self.db.sql.append(sql)
        if params:self.db.params.append(params)
    def fetchone(self):return self.db.row
class Tx:
    def __enter__(self):return self
    def __exit__(self,*args):return False
class DB:
    def __init__(self,row=("unknown",None,True)):
        self.row=row;self.sql=[];self.params=[]
    def transaction(self):return Tx()
    def cursor(self):return Cursor(self)
class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.db=DB();self.calls=[]
    def get(self,path):
        self.calls.append(path)
        return {"id":"o1","client_order_id":"intraday-1","status":"filled"}
    def run_check(self,**changes):
        args=dict(conn=self.db,session_date=date(2026,11,30),
                  client_order_id="intraday-1",broker_base=PAPER,
                  account_verified=True,get=self.get)
        args.update(changes)
        return reconcile(**args)
    def test_observation(self):self.assertEqual(self.run_check()["broker_order_id"],"o1")
    def test_not_persisted(self):self.assertFalse(self.run_check()["durable_ack_persisted"])
    def test_non_atomic(self):self.assertFalse(self.run_check()["atomic_broker_database_snapshot"])
    def test_no_writes(self):
        r=self.run_check()
        self.assertEqual((r["database_writes"],r["broker_writes"]),(0,0))
        self.assertTrue(all(s.strip().startswith(("SET TRANSACTION READ ONLY","SELECT")) for s in self.db.sql))
    def test_not_executable(self):self.assertFalse(self.run_check()["execution_enabled"])
    def test_no_auto(self):self.assertFalse(self.run_check()["automatic_trading_enabled"])
    def test_no_retry(self):self.assertFalse(self.run_check()["retry_submission"])
    def test_no_flatness(self):self.assertFalse(self.run_check()["position_flat_verified"])
    def test_blocked_session_required(self):
        self.db.row=("unknown",None,False)
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check()
    def test_missing_intent(self):
        self.db.row=None
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check()
    def test_reserved_intent(self):
        self.db.row=("reserved",None,True)
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check()
    def test_existing_broker_id(self):
        self.db.row=("unknown","o1",True)
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check()
    def test_live_base(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(broker_base="https://api.alpaca.markets")
    def test_account_not_verified(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(account_verified=False)
    def test_bad_client(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(client_order_id="swing-1")
    def test_bad_date(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(session_date="2026-11-30")
    def test_broker_timeout(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_wrong_broker_identity(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(get=lambda _: {"id":"o1","client_order_id":"intraday-2","status":"filled"})
    def test_invalid_broker_status(self):
        with self.assertRaises(ProductionSnapshotBlocked):self.run_check(get=lambda _: {"id":"o1","client_order_id":"intraday-1","status":"nonsense"})
    def test_exact_client_lookup(self):
        self.run_check()
        self.assertEqual(len(self.calls),1)
        self.assertIn("client_order_id=intraday-1",self.calls[0])
if __name__=="__main__":unittest.main()
