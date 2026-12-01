"""Fail-closed disposable fill reconciliation and durable checkpoint tests."""
import os
import unittest
from pathlib import Path
from decimal import Decimal
import psycopg

TABLE="intraday_paper.broker_fills_disposable"
def reconcile(account,broker,ledger):
    if not account or any(x.get("account_id")!=account for x in broker+ledger):
        return {"certified":False,"reason":"account_mismatch"}
    def keyed(records):
        out={}
        for r in records:
            key=r.get("fill_id")
            if not key or key in out:
                return None
            try:
                qty=Decimal(str(r["quantity"]))
                if not qty.is_finite() or qty<=0: return None
                out[key]=(r["order_id"],r["symbol"],r["side"],qty)
            except (KeyError,ValueError,TypeError,ArithmeticError):
                return None
        return out
    b,l=keyed(broker),keyed(ledger)
    if b is None or l is None:return {"certified":False,"reason":"invalid_or_duplicate"}
    return {"certified":False,"reason":"comparison_only",
            "missing":len(b.keys()-l.keys()),
            "unexpected":len(l.keys()-b.keys()),
            "mismatched":sum(b[k]!=l[k] for k in b.keys()&l.keys())}

class ReconciliationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES":raise RuntimeError("disposable_only")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        cls.conn=psycopg.connect(cls.url,connect_timeout=5)
        cls.conn.autocommit=True
        with cls.conn.cursor() as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
            c.execute("""CREATE TABLE IF NOT EXISTS intraday_paper.reconcile_checkpoint_disposable
                (account_id text PRIMARY KEY, sequence bigint NOT NULL CHECK(sequence>=0))""")
    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as c:c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
        cls.conn.close()
    def setUp(self):
        with self.conn.cursor() as c:
            c.execute(f"TRUNCATE {TABLE}")
            c.execute("TRUNCATE intraday_paper.reconcile_checkpoint_disposable")
    def sample(self,fill="f1",account="a",quantity="2",side="buy"):
        return dict(account_id=account,fill_id=fill,order_id="o1",symbol="F",side=side,quantity=quantity)
    def test_quantity_mismatch(self):
        r=reconcile("a",[self.sample(quantity="3")],[self.sample()])
        self.assertEqual(r["mismatched"],1)
        self.assertFalse(r["certified"])
    def test_side_mismatch(self):
        self.assertEqual(reconcile("a",[self.sample(side="sell")],[self.sample()])["mismatched"],1)
    def test_duplicate_broker_fill(self):
        self.assertEqual(reconcile("a",[self.sample(),self.sample()],[self.sample()])["reason"],"invalid_or_duplicate")
    def test_cross_account_contamination(self):
        self.assertEqual(reconcile("a",[self.sample(account="b")],[])["reason"],"account_mismatch")
    def test_missing_and_unexpected(self):
        r=reconcile("a",[self.sample("f1")],[self.sample("f2")])
        self.assertEqual((r["missing"],r["unexpected"]),(1,1))
    def test_durable_checkpoint_restart(self):
        with self.conn.cursor() as c:
            c.execute("""INSERT INTO intraday_paper.reconcile_checkpoint_disposable
                VALUES ('a',10)""")
        with psycopg.connect(self.url,connect_timeout=5) as other:
            with other.cursor() as c:
                c.execute("SELECT sequence FROM intraday_paper.reconcile_checkpoint_disposable WHERE account_id='a'")
                self.assertEqual(c.fetchone()[0],10)
    def test_checkpoint_cannot_regress(self):
        with self.conn.cursor() as c:
            c.execute("INSERT INTO intraday_paper.reconcile_checkpoint_disposable VALUES ('a',10)")
            c.execute("""INSERT INTO intraday_paper.reconcile_checkpoint_disposable VALUES ('a',9)
                ON CONFLICT (account_id) DO UPDATE SET sequence=EXCLUDED.sequence
                WHERE intraday_paper.reconcile_checkpoint_disposable.sequence < EXCLUDED.sequence""")
            c.execute("SELECT sequence FROM intraday_paper.reconcile_checkpoint_disposable WHERE account_id='a'")
            self.assertEqual(c.fetchone()[0],10)
    def test_matching_records_never_certify_by_themselves(self):
        r=reconcile("a",[self.sample()],[self.sample()])
        self.assertEqual((r["missing"],r["unexpected"],r["mismatched"]),(0,0,0))
        self.assertFalse(r["certified"])
if __name__=="__main__":unittest.main()
