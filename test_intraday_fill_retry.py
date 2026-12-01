"""Disposable PostgreSQL and offline retry-policy tests."""
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import psycopg
from intraday_fill_retry import ingest_with_retries,RetryExhausted

def fill(fid="f1",qty="1"):
    return {"id":fid,"order_id":"o1","symbol":"F","side":"buy","qty":qty,
            "price":"10","transaction_time":"2026-12-01T15:00:00Z","activity_type":"FILL"}

class RetryTests(unittest.TestCase):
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
    def test_normal_ingestion_single_attempt(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            result=ingest_with_retries(c,"a",[fill()])
        self.assertEqual((result["attempts"],result["inserted"]),(1,1))
        self.assertFalse(result["execution_enabled"])
    def test_idempotent_replay(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_with_retries(c,"a",[fill()])
            result=ingest_with_retries(c,"a",[fill()])
        self.assertEqual((result["replayed"],len(self.rows())),(1,1))
    def test_conflicting_fill_is_not_retried(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_with_retries(c,"a",[fill()])
            calls=[0]
            def counted(conn,account,activities):
                calls[0]+=1
                from intraday_atomic_fill_ingestion import ingest
                return ingest(conn,account,activities)
            with self.assertRaises(ValueError):
                ingest_with_retries(c,"a",[fill(qty="2")],attempt_fn=counted)
        self.assertEqual(calls[0],1)
        self.assertEqual(len(self.rows()),1)
    def test_invalid_activity_not_retried(self):
        from intraday_alpaca_fill_parser import FillParseBlocked
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(FillParseBlocked):
                ingest_with_retries(c,"a",[fill(qty="NaN")])
        self.assertEqual(self.rows(),[])
    def test_lock_timeout_retries_after_release(self):
        acquired=threading.Event()
        release=threading.Event()
        def hold():
            with psycopg.connect(self.url) as c:
                c.execute("LOCK TABLE intraday_paper.broker_fills_disposable IN ACCESS EXCLUSIVE MODE")
                acquired.set()
                release.wait(timeout=4)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(hold)
            try:
                self.assertTrue(acquired.wait(timeout=4))
                with psycopg.connect(self.url,autocommit=True) as c:
                    c.execute("SET lock_timeout='80ms'")
                    sleeps=[0]
                    def unlock_after_first(delay):
                        sleeps[0]+=1
                        release.set()
                        future.result(timeout=4)
                    result=ingest_with_retries(c,"a",[fill()],base_delay=0.01,sleep_fn=unlock_after_first)
                    self.assertEqual(result["attempts"],2)
                    self.assertEqual(sleeps[0],1)
            finally:
                release.set()
                future.result(timeout=4)
        self.assertEqual(len(self.rows()),1)
    def test_persistent_lock_exhausts_with_no_partial_writes(self):
        acquired=threading.Event()
        release=threading.Event()
        def hold():
            with psycopg.connect(self.url) as c:
                c.execute("LOCK TABLE intraday_paper.broker_fills_disposable IN ACCESS EXCLUSIVE MODE")
                acquired.set()
                release.wait(timeout=4)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future=pool.submit(hold)
            try:
                self.assertTrue(acquired.wait(timeout=4))
                with psycopg.connect(self.url,autocommit=True) as c:
                    c.execute("SET lock_timeout='70ms'")
                    with self.assertRaises(RetryExhausted):
                        ingest_with_retries(c,"a",[fill()],max_attempts=2,base_delay=0)
            finally:
                release.set()
                future.result(timeout=4)
        self.assertEqual(self.rows(),[])
    def test_invalid_retry_limits(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            for limit in (0,6,True):
                with self.assertRaises(ValueError):
                    ingest_with_retries(c,"a",[],max_attempts=limit)
    def test_unsupported_database_failure_not_retried(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            calls=[0]
            def fail(conn,account,activities):
                calls[0]+=1
                raise psycopg.errors.UniqueViolation("synthetic_constraint_failure")
            with self.assertRaises(psycopg.errors.UniqueViolation):
                ingest_with_retries(c,"a",[],attempt_fn=fail)
        self.assertEqual(calls[0],1)
if __name__=="__main__":unittest.main()
