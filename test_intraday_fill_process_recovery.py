"""Real child-process SIGKILL recovery tests against disposable PostgreSQL."""
import os
import select
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path
import psycopg
from intraday_fill_checkpoint_disposable import ingest_checkpoint

def fill(fid):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":"1","price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

class ProcessRecoveryTests(unittest.TestCase):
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
    def state(self):
        with psycopg.connect(self.url) as c:
            fills=c.execute("SELECT fill_id FROM intraday_paper.broker_fills_disposable ORDER BY fill_id").fetchall()
            checkpoint=c.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable WHERE account_id='a'").fetchone()
        return [r[0] for r in fills],checkpoint
    def kill_child(self,mode):
        proc=subprocess.Popen([sys.executable,"-u","intraday_fill_crash_worker_disposable.py",mode],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                              env=os.environ.copy())
        try:
            ready,_,_=select.select([proc.stdout],[],[],10)
            if not ready:
                raise AssertionError("worker_never_reached_checkpoint")
            marker=proc.stdout.readline().strip()
            self.assertEqual(marker,"READY_"+mode.upper())
            self.assertIsNone(proc.poll(),"worker_exited_before_termination")
            proc.kill()
            _,stderr=proc.communicate(timeout=6)
            self.assertEqual(proc.returncode,-signal.SIGKILL,stderr)
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate(timeout=6)
    def test_kill_during_open_transaction_rolls_back(self):
        self.kill_child("before_commit")
        self.assertEqual(self.state(),([],None))
    def test_restart_after_precommit_kill_ingests_once(self):
        self.kill_child("before_commit")
        with psycopg.connect(self.url,autocommit=True) as c:
            result=ingest_checkpoint(c,"a",[fill("f1")],1)
        self.assertEqual(result["inserted"],1)
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_kill_after_commit_preserves_records(self):
        self.kill_child("after_commit")
        self.assertEqual(self.state(),(["f1"],(1,1)))
    def test_restart_after_postcommit_kill_replays(self):
        self.kill_child("after_commit")
        with psycopg.connect(self.url,autocommit=True) as c:
            result=ingest_checkpoint(c,"a",[fill("f1")],1)
        self.assertEqual(result["replayed"],1)
        self.assertEqual(result["inserted"],0)
        self.assertEqual(self.state(),(["f1"],(1,1)))
if __name__=="__main__":
    unittest.main()
