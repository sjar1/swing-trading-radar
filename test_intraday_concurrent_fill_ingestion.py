"""Concurrent disposable fill ingestion tests; no broker or production access."""
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from intraday_atomic_fill_ingestion import ingest

def fill(fid="f1",qty="1"):
    return {"id":fid,"order_id":"o1","symbol":"F","side":"buy",
            "qty":qty,"price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

class ConcurrentIngestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_flags_required")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
        with psycopg.connect(cls.url,autocommit=True) as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
    @classmethod
    def tearDownClass(cls):
        with psycopg.connect(cls.url,autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
    def setUp(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("TRUNCATE intraday_paper.broker_fills_disposable")
    def rows(self):
        with psycopg.connect(self.url) as c:
            return c.execute("SELECT account_id,fill_id,quantity FROM intraday_paper.broker_fills_disposable ORDER BY account_id,fill_id").fetchall()
    def race(self,left,right):
        gate=threading.Barrier(2)
        def worker(records):
            with psycopg.connect(self.url,connect_timeout=5,autocommit=True) as conn:
                conn.execute("SET lock_timeout = '4000ms'")
                conn.execute("SET statement_timeout = '8000ms'")
                gate.wait(timeout=5)
                try:
                    return ("ok",ingest(conn,"a",records))
                except ValueError as e:
                    return ("blocked",str(e))
        with ThreadPoolExecutor(max_workers=2) as pool:
            a=pool.submit(worker,left)
            b=pool.submit(worker,right)
            return a.result(timeout=15),b.result(timeout=15)
    def test_same_fill_simultaneous_no_duplicate(self):
        results=self.race([fill()],[fill()])
        self.assertEqual([x[0] for x in results],["ok","ok"])
        self.assertEqual(len(self.rows()),1)
        self.assertEqual(sum(x[1]["inserted"] for x in results),1)
    def test_conflicting_fill_simultaneous_rejects_one(self):
        results=self.race([fill(qty="1")],[fill(qty="2")])
        self.assertEqual(sorted(x[0] for x in results),["blocked","ok"])
        self.assertEqual(len(self.rows()),1)
        self.assertIn(self.rows()[0][2],(1,2))
    def test_simultaneous_disjoint_fills(self):
        results=self.race([fill("f1")],[fill("f2")])
        self.assertEqual([x[0] for x in results],["ok","ok"])
        self.assertEqual(len(self.rows()),2)
    def test_conflicting_batch_rolls_back_other_new_fill(self):
        results=self.race([fill("f1",qty="1"),fill("f2")],
                          [fill("f1",qty="2"),fill("f3")])
        self.assertEqual(sorted(x[0] for x in results),["blocked","ok"])
        rows=self.rows()
        self.assertEqual(len(rows),2)
        self.assertEqual({r[1] for r in rows} in ({"f1","f2"},{"f1","f3"}),True)
    def test_replay_after_concurrent_writers(self):
        self.race([fill()],[fill()])
        with psycopg.connect(self.url,autocommit=True) as conn:
            result=ingest(conn,"a",[fill()])
        self.assertEqual(result["replayed"],1)
        self.assertEqual(len(self.rows()),1)
if __name__=="__main__":unittest.main()
