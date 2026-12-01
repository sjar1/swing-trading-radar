"""Disposable immutable batch receipt replay validation."""
import os
import unittest
from pathlib import Path
import psycopg
from intraday_fill_checkpoint_disposable import ingest_checkpoint

def fill(fid,qty="1",price="10"):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":qty,"price":price,"transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}
class ReceiptTests(unittest.TestCase):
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
    def put(self,rows,seq=1,account="a",fail_at=None):
        with psycopg.connect(self.url,autocommit=True) as c:
            return ingest_checkpoint(c,account,rows,seq,fail_at=fail_at)
    def receipts(self):
        with psycopg.connect(self.url) as c:
            return c.execute("SELECT account_id,sequence,batch_digest FROM intraday_paper.fill_checkpoint_receipts_disposable ORDER BY account_id,sequence").fetchall()
    def test_exact_replay(self):
        self.put([fill("f1")])
        self.assertEqual(self.put([fill("f1")])["inserted"],0)
        self.assertEqual(len(self.receipts()),1)
    def test_order_independent_replay(self):
        self.put([fill("f1"),fill("f2")])
        self.assertEqual(self.put([fill("f2"),fill("f1")])["inserted"],0)
    def test_different_prior_subset_rejected(self):
        self.put([fill("f1"),fill("f2")])
        with self.assertRaisesRegex(ValueError,"checkpoint_replay_digest_mismatch"):
            self.put([fill("f1")])
    def test_different_existing_fill_rejected(self):
        self.put([fill("f1"),fill("f2")])
        with self.assertRaisesRegex(ValueError,"checkpoint_replay_digest_mismatch"):
            self.put([fill("f2")])
    def test_price_change_rejected(self):
        self.put([fill("f1")])
        with self.assertRaisesRegex(ValueError,"checkpoint_replay_digest_mismatch"):
            self.put([fill("f1",price="11")])
    def test_quantity_change_rejected(self):
        self.put([fill("f1")])
        with self.assertRaisesRegex(ValueError,"checkpoint_replay_digest_mismatch"):
            self.put([fill("f1",qty="2")])
    def test_new_sequence_and_immutable_receipts(self):
        self.put([fill("f1")])
        self.put([fill("f2")],2)
        self.assertEqual(len(self.receipts()),2)
        with self.assertRaisesRegex(ValueError,"checkpoint_regression"):
            self.put([fill("f1")],1)
    def test_rollback_leaves_no_receipt(self):
        with self.assertRaises(RuntimeError):
            self.put([fill("f1")],fail_at="before_commit")
        self.assertEqual(self.receipts(),[])
        self.put([fill("f1")])
        self.assertEqual(len(self.receipts()),1)
    def test_after_commit_restart_replays(self):
        with self.assertRaises(RuntimeError):
            self.put([fill("f1")],fail_at="after_commit")
        self.assertEqual(self.put([fill("f1")])["inserted"],0)
    def test_account_isolation(self):
        self.put([fill("f1")],account="a")
        self.put([fill("f1")],account="b")
        self.assertEqual(len(self.receipts()),2)
if __name__=="__main__":unittest.main()
