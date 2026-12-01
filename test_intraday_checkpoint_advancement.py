"""Isolated transaction and restart replay tests for checkpoint advancement."""
import os
from pathlib import Path
import unittest
import psycopg
from intraday_checkpoint_advancement import advance, CheckpointBlocked


class AdvancementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE") != "YES" or os.environ.get("INTRADAY_PAPER_ORDERS") != "0":
            raise RuntimeError("disposable_only")
        url = os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in url:
            raise RuntimeError("localhost_only")
        cls.url = url
        cls.conn = psycopg.connect(url, connect_timeout=5)
        cls.conn.autocommit = True
        with cls.conn.cursor() as cur:
            cur.execute(Path("intraday_fill_checkpoint_disposable.sql").read_text())

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
        cls.conn.close()

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute("TRUNCATE intraday_paper.fill_checkpoint_receipts_disposable, intraday_paper.fill_checkpoint_disposable")

    def test_first_advance_and_idempotent_replay(self):
        self.assertEqual(advance(self.conn,"paper-a",1,b"fill-1"),"advanced")
        self.assertEqual(advance(self.conn,"paper-a",1,b"fill-1"),"already_applied")
        with self.conn.cursor() as cur:
            cur.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable WHERE account_id='paper-a'")
            self.assertEqual(cur.fetchone(),(1,1))
            cur.execute("SELECT count(*) FROM intraday_paper.fill_checkpoint_receipts_disposable WHERE account_id='paper-a'")
            self.assertEqual(cur.fetchone()[0],1)

    def test_conflicting_replay_rolls_back(self):
        advance(self.conn,"paper-a",1,b"fill-1")
        with self.assertRaises(CheckpointBlocked):
            advance(self.conn,"paper-a",1,b"tampered")
        with self.conn.cursor() as cur:
            cur.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable WHERE account_id='paper-a'")
            self.assertEqual(cur.fetchone(),(1,1))

    def test_gap_rejected_without_partial_write(self):
        with self.assertRaises(CheckpointBlocked):
            advance(self.conn,"paper-a",2,b"fill-2")
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM intraday_paper.fill_checkpoint_disposable")
            self.assertEqual(cur.fetchone()[0],0)

    def test_restart_connection_replay(self):
        advance(self.conn,"paper-a",1,b"fill-1")
        with psycopg.connect(self.url,connect_timeout=5) as restarted:
            self.assertEqual(advance(restarted,"paper-a",1,b"fill-1"),"already_applied")
            self.assertEqual(advance(restarted,"paper-a",2,b"fill-2"),"advanced")
        with self.conn.cursor() as cur:
            cur.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable WHERE account_id='paper-a'")
            self.assertEqual(cur.fetchone(),(2,2))

    def test_account_isolation(self):
        self.assertEqual(advance(self.conn,"paper-a",1,b"a"),"advanced")
        self.assertEqual(advance(self.conn,"paper-b",1,b"b"),"advanced")

    def test_invalid_input(self):
        for account,seq,payload in [("",1,b"x"),("a",0,b"x"),("a",True,b"x"),("a",1,"not bytes")]:
            with self.subTest(account=account,seq=seq):
                with self.assertRaises(CheckpointBlocked):
                    advance(self.conn,account,seq,payload)


if __name__ == "__main__":
    unittest.main()
