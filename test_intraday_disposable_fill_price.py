"""Disposable price persistence, conflict, rollback and audit regression tests."""
import os
import unittest
from pathlib import Path
import psycopg
from intraday_atomic_fill_ingestion import ingest
from intraday_fill_checkpoint_disposable import ingest_checkpoint
from intraday_disposable_integrity_audit import audit

def fill(fid,price="10"):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy","qty":"1",
            "price":price,"transaction_time":"2026-12-01T15:00:00Z","activity_type":"FILL"}
class PriceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise RuntimeError("disposable_only")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        with psycopg.connect(cls.url,autocommit=True) as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
            c.execute(Path("intraday_fill_checkpoint_disposable.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(cls.url,autocommit=True) as c:c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
    def setUp(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("TRUNCATE intraday_paper.fill_checkpoint_receipts_disposable, intraday_paper.fill_checkpoint_disposable, intraday_paper.broker_fills_disposable")
    def put(self,rows,seq=1):
        with psycopg.connect(self.url,autocommit=True) as c:return ingest_checkpoint(c,"a",rows,seq)
    def prices(self):
        with psycopg.connect(self.url) as c:
            return c.execute("SELECT fill_id,price FROM intraday_paper.broker_fills_disposable ORDER BY fill_id").fetchall()
    def check(self,rows):
        with psycopg.connect(self.url,autocommit=True) as c:return audit(c,"a",rows,expected_sequence=1)
    def test_price_persisted_after_reconnect(self):
        self.put([fill("f1","10.125")])
        self.assertEqual(str(self.prices()[0][1]),"10.12500000")
    def test_identical_replay_no_duplicate(self):
        self.put([fill("f1")])
        self.assertEqual(self.put([fill("f1")])["inserted"],0)
        self.assertEqual(len(self.prices()),1)
    def test_changed_price_replay_rejected(self):
        self.put([fill("f1")])
        with self.assertRaisesRegex(ValueError,"checkpoint_replay_digest_mismatch"):
            self.put([fill("f1","11")])
        self.assertEqual(len(self.prices()),1)
    def test_changed_price_direct_ingestion_rejected(self):
        self.put([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaisesRegex(ValueError,"conflicting_duplicate_fill"):
                ingest(c,"a",[fill("f1","11")])
    def test_price_mismatch_audit_detected(self):
        self.put([fill("f1")])
        r=self.check([fill("f1","11")])
        self.assertEqual(r["price_mismatch_fill_ids"],["f1"])
        self.assertIn("fill_price_mismatch",r["blockers"])
    def test_price_match_audit_still_not_certified(self):
        self.put([fill("f1")])
        r=self.check([fill("f1")])
        self.assertEqual(r["price_mismatch_fill_ids"],[])
        self.assertFalse(r["certified"])
    def test_invalid_price_rolls_back_entire_batch(self):
        with self.assertRaises(ValueError):
            self.put([fill("f1"),fill("f2","0")])
        self.assertEqual(self.prices(),[])
    def test_simulated_interruption_rolls_back(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(RuntimeError):
                ingest(c,"a",[fill("f1")],fail_after=1)
        self.assertEqual(self.prices(),[])
    def test_account_scoped_prices(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest(c,"a",[fill("f1","10")])
            ingest(c,"b",[fill("f1","11")])
            rows=c.execute("SELECT account_id,price FROM intraday_paper.broker_fills_disposable ORDER BY account_id").fetchall()
        self.assertEqual([str(x[1]) for x in rows],["10.00000000","11.00000000"])
if __name__=="__main__":unittest.main()
