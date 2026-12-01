"""Disposable PostgreSQL tests for checkpoint history integrity."""
import os
from pathlib import Path
import unittest
import psycopg
from intraday_checkpoint_advancement import advance
from intraday_checkpoint_integrity import verify_checkpoint_history, CheckpointIntegrityBlocked


class CheckpointIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE") != "YES" or os.environ.get("INTRADAY_PAPER_ORDERS") != "0":
            raise RuntimeError("disposable_only")
        url = os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in url:
            raise RuntimeError("localhost_only")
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

    def test_empty_and_valid_history(self):
        self.assertEqual(verify_checkpoint_history(self.conn, "paper-a")["status"], "empty")
        advance(self.conn, "paper-a", 1, b"one")
        advance(self.conn, "paper-a", 2, b"two")
        result = verify_checkpoint_history(self.conn, "paper-a")
        self.assertEqual((result["status"], result["sequence"]), ("consistent", 2))
        self.assertFalse(result["execution_enabled"])

    def test_missing_receipt_fails_closed(self):
        advance(self.conn, "paper-a", 1, b"one")
        advance(self.conn, "paper-a", 2, b"two")
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM intraday_paper.fill_checkpoint_receipts_disposable WHERE account_id='paper-a' AND sequence=1")
        with self.assertRaises(CheckpointIntegrityBlocked):
            verify_checkpoint_history(self.conn, "paper-a")

    def test_checkpoint_count_mismatch_fails_closed(self):
        advance(self.conn, "paper-a", 1, b"one")
        with self.conn.cursor() as cur:
            cur.execute("UPDATE intraday_paper.fill_checkpoint_disposable SET fill_count=0 WHERE account_id='paper-a'")
        with self.assertRaises(CheckpointIntegrityBlocked):
            verify_checkpoint_history(self.conn, "paper-a")

    def test_orphan_receipt_fails_closed(self):
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable(account_id,sequence,batch_digest) VALUES ('paper-a',1,%s)", ("a"*64,))
        with self.assertRaises(CheckpointIntegrityBlocked):
            verify_checkpoint_history(self.conn, "paper-a")

    def test_account_scoped_history(self):
        advance(self.conn, "paper-a", 1, b"one")
        advance(self.conn, "paper-b", 1, b"two")
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM intraday_paper.fill_checkpoint_receipts_disposable WHERE account_id='paper-b'")
        self.assertEqual(verify_checkpoint_history(self.conn, "paper-a")["status"], "consistent")
        with self.assertRaises(CheckpointIntegrityBlocked):
            verify_checkpoint_history(self.conn, "paper-b")

    def test_invalid_account_fails_closed(self):
        with self.assertRaises(CheckpointIntegrityBlocked):
            verify_checkpoint_history(self.conn, "")


if __name__ == "__main__":
    unittest.main()
