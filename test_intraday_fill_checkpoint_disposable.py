"""Crash-recovery tests against disposable PostgreSQL only."""
import os
import unittest
from pathlib import Path
import psycopg
from intraday_fill_checkpoint_disposable import ingest_checkpoint

def fill(fid):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":"1","price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

class CheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_only")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        with psycopg.connect(cls.url,autocommit=True) as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
            c.execute(Path("intraday_fill_checkpoint_disposable.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(cls.url,autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
    def setUp(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("TRUNCATE intraday_paper.broker_fills_disposable, intraday_paper.fill_checkpoint_disposable, intraday_paper.fill_checkpoint_receipts_disposable")
    def state(self,account="a"):
        with psycopg.connect(self.url) as c:
            fills=c.execute("SELECT fill_id FROM intraday_paper.broker_fills_disposable WHERE account_id=%s ORDER BY fill_id",(account,)).fetchall()
            cp=c.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable WHERE account_id=%s",(account,)).fetchone()
        return [x[0] for x in fills],cp
    def test_atomic_commit_and_reopen(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            r=ingest_checkpoint(c,"a",[fill("f1")],1)
            self.assertFalse(r["execution_enabled"])
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_crash_before_checkpoint_rolls_back(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(RuntimeError):
                ingest_checkpoint(c,"a",[fill("f1")],1,fail_at="before_checkpoint")
        self.assertEqual(self.state(),([],None))
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,"a",[fill("f1")],1)
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_crash_before_commit_rolls_back(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(RuntimeError):
                ingest_checkpoint(c,"a",[fill("f1")],1,fail_at="before_commit")
        self.assertEqual(self.state(),([],None))
    def test_crash_after_commit_replays_idempotently(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(RuntimeError):
                ingest_checkpoint(c,"a",[fill("f1")],1,fail_at="after_commit")
        self.assertEqual(self.state(),(["f1"],(1,1)))
        with psycopg.connect(self.url,autocommit=True) as c:
            r=ingest_checkpoint(c,"a",[fill("f1")],1)
        self.assertEqual(r["replayed"],1)
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_sequence_gap_and_regression_blocked(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,"a",[fill("f1")],1)
            for seq in (0,3):
                with self.assertRaises(ValueError):
                    ingest_checkpoint(c,"a",[fill("f2")],seq)
            ingest_checkpoint(c,"a",[fill("f2")],2)
            with self.assertRaises(ValueError):
                ingest_checkpoint(c,"a",[fill("f3")],1)
        self.assertEqual(self.state(),(["f1","f2"],(2,2)))
    def test_conflicting_replay_rolls_back(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,"a",[fill("f1")],1)
            with self.assertRaises(ValueError):
                ingest_checkpoint(c,"a",[fill("f2")],1)
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_account_isolation(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,"a",[fill("f1")],1)
            ingest_checkpoint(c,"b",[fill("f1")],1)
        self.assertEqual(self.state("a"),(["f1"],(1,1)))
        self.assertEqual(self.state("b"),(["f1"],(1,1)))
    def test_checkpoint_cannot_advance_on_bad_fill(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,"a",[fill("f1")],1)
            bad=fill("f2");bad["qty"]="NaN"
            with self.assertRaises(ValueError):
                ingest_checkpoint(c,"a",[bad],2)
        self.assertEqual(self.state(),(["f1"],(1,1)))
if __name__=="__main__":unittest.main()
