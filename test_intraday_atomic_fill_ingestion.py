import unittest
import os
from pathlib import Path
import psycopg
from intraday_atomic_fill_ingestion import ingest
from intraday_alpaca_fill_parser import FillParseBlocked

def fill(fid="f1",qty="1",side="buy"):
    return {"id":fid,"order_id":"o1","symbol":"F","side":side,
        "qty":qty,"price":"10","transaction_time":"2026-12-01T15:00:00Z",
        "activity_type":"FILL"}
class AtomicFillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_only")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        cls.conn=psycopg.connect(cls.url,connect_timeout=5)
        cls.conn.autocommit=True
        with cls.conn.cursor() as c:c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as c:c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
        cls.conn.close()
    def setUp(self):
        with self.conn.cursor() as c:c.execute("TRUNCATE intraday_paper.broker_fills_disposable")
    def count(self):
        with self.conn.cursor() as c:
            c.execute("SELECT count(*) FROM intraday_paper.broker_fills_disposable")
            return c.fetchone()[0]
    def test_atomic_batch(self):
        r=ingest(self.conn,"a",[fill(),fill("f2")])
        self.assertEqual((r["inserted"],self.count()),(2,2))
        self.assertFalse(r["certified"])
    def test_identical_replay_is_idempotent(self):
        ingest(self.conn,"a",[fill()])
        r=ingest(self.conn,"a",[fill()])
        self.assertEqual((r["inserted"],r["replayed"],self.count()),(0,1,1))
    def test_conflicting_duplicate_rolls_back_new_records(self):
        ingest(self.conn,"a",[fill()])
        with self.assertRaises(ValueError):
            ingest(self.conn,"a",[fill("f2"),fill(qty="3")])
        self.assertEqual(self.count(),1)
    def test_invalid_late_record_prevents_all_writes(self):
        with self.assertRaises(FillParseBlocked):
            ingest(self.conn,"a",[fill(),fill("f2",qty="NaN")])
        self.assertEqual(self.count(),0)
    def test_interruption_rolls_back_entire_batch(self):
        with self.assertRaises(RuntimeError):
            ingest(self.conn,"a",[fill(),fill("f2")],fail_after=1)
        self.assertEqual(self.count(),0)
    def test_restart_replay(self):
        with self.assertRaises(RuntimeError):
            ingest(self.conn,"a",[fill(),fill("f2")],fail_after=1)
        with psycopg.connect(self.url,connect_timeout=5) as other:
            r=ingest(other,"a",[fill(),fill("f2")])
            self.assertEqual(r["inserted"],2)
        self.assertEqual(self.count(),2)
    def test_separate_account_namespace(self):
        ingest(self.conn,"a",[fill()])
        ingest(self.conn,"b",[fill()])
        self.assertEqual(self.count(),2)
    def test_empty_batch_no_write(self):
        self.assertEqual(ingest(self.conn,"a",[])["inserted"],0)
        self.assertEqual(self.count(),0)
if __name__=="__main__":unittest.main()
