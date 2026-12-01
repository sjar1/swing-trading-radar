"""Disposable-only overlapping batch stress and rollback tests.

No production database credentials, broker calls, or trading operations.
"""
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from intraday_atomic_fill_ingestion import ingest

def fill(fid, qty="1"):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":qty,"price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

class StressTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_only")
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
            return c.execute("SELECT fill_id,quantity FROM intraday_paper.broker_fills_disposable ORDER BY fill_id").fetchall()
    def parallel(self,batches):
        gate=threading.Barrier(len(batches))
        def worker(batch):
            with psycopg.connect(self.url,autocommit=True,connect_timeout=5) as c:
                c.execute("SET lock_timeout='1000ms'")
                c.execute("SET statement_timeout='5000ms'")
                gate.wait(timeout=5)
                try:
                    return ("ok",ingest(c,"a",batch))
                except (psycopg.Error,ValueError) as e:
                    return ("blocked",type(e).__name__)
        with ThreadPoolExecutor(max_workers=len(batches)) as pool:
            futures=[pool.submit(worker,b) for b in batches]
            return [f.result(timeout=12) for f in futures]
    def test_reversed_order_overlap_never_corrupts(self):
        batches=[[fill("a"),fill("b")],[fill("b"),fill("a")]]
        results=self.parallel(batches)
        self.assertEqual([x[0] for x in results],["ok","ok"])
        rows=self.rows()
        self.assertEqual(len(rows),len({r[0] for r in rows}))
        self.assertTrue(set(r[0] for r in rows).issubset({"a","b"}))
        # At least one committed transaction must have written the full batch.
        self.assertEqual({r[0] for r in rows},{"a","b"})
    def test_multiple_workers_same_batch(self):
        results=self.parallel([[fill("a"),fill("b")] for _ in range(4)])
        self.assertTrue(any(r[0]=="ok" for r in results))
        self.assertEqual(len(self.rows()),2)
    def test_conflicting_batches_do_not_mix(self):
        results=self.parallel([[fill("a","1"),fill("b","1")],
                               [fill("b","2"),fill("a","2")]])
        self.assertEqual(sorted(r[0] for r in results),["blocked","ok"])
        rows=self.rows()
        self.assertEqual(len(rows),2)
        self.assertEqual(len({str(r[1]) for r in rows}),1)
    def test_failed_batch_can_retry_after_rollback(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(RuntimeError):
                ingest(c,"a",[fill("a"),fill("b")],fail_after=1)
            self.assertEqual(self.rows(),[])
            result=ingest(c,"a",[fill("a"),fill("b")])
            self.assertEqual(result["inserted"],2)
    def test_lock_timeout_aborts_without_partial_commit(self):
        locked=threading.Event()
        release=threading.Event()
        def hold_lock():
            with psycopg.connect(self.url) as c:
                c.execute("LOCK TABLE intraday_paper.broker_fills_disposable IN ACCESS EXCLUSIVE MODE")
                locked.set()
                release.wait(timeout=5)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(hold_lock)
            try:
                self.assertTrue(locked.wait(timeout=5))
                with psycopg.connect(self.url,autocommit=True) as c:
                    c.execute("SET lock_timeout='150ms'")
                    with self.assertRaises(psycopg.errors.LockNotAvailable):
                        ingest(c,"a",[fill("a"),fill("b")])
            finally:
                release.set()
                future.result(timeout=6)
        self.assertEqual(self.rows(),[])
    def test_opposite_order_identical_batches_repeat(self):
        for _ in range(5):
            with psycopg.connect(self.url,autocommit=True) as c:
                c.execute("TRUNCATE intraday_paper.broker_fills_disposable")
            results=self.parallel([[fill("a"),fill("b")],[fill("b"),fill("a")]])
            self.assertEqual([r[0] for r in results],["ok","ok"])
            self.assertEqual(len(self.rows()),2)
    def test_replay_after_overlap(self):
        self.parallel([[fill("a"),fill("b")],[fill("b"),fill("a")]])
        with psycopg.connect(self.url,autocommit=True) as c:
            r=ingest(c,"a",[fill("a"),fill("b")])
        self.assertEqual(r["replayed"],2)
        self.assertEqual(len(self.rows()),2)
if __name__=="__main__":unittest.main()
