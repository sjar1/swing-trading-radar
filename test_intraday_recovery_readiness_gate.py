"""Disposable PostgreSQL tests for fail-closed recovery readiness."""
import os
from pathlib import Path
import unittest
import psycopg
from intraday_checkpoint_advancement import advance
from intraday_recovery_readiness_gate import assess_recovery


class RecoveryReadinessTests(unittest.TestCase):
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

    def test_empty_history_blocks(self):
        result = assess_recovery(self.conn, "paper-a")
        self.assertIn("checkpoint_history_not_established", result["reasons"])
        self.assertFalse(result["execution_enabled"])

    def test_corruption_blocks_even_if_other_evidence_true(self):
        advance(self.conn, "paper-a", 1, b"one")
        with self.conn.cursor() as cur:
            cur.execute("DELETE FROM intraday_paper.fill_checkpoint_receipts_disposable WHERE account_id='paper-a'")
        result = assess_recovery(self.conn, "paper-a", True, True, True, True)
        self.assertEqual(result["status"], "blocked")
        self.assertIn("checkpoint_integrity_failed", result["reasons"])
        self.assertFalse(result["entry_permitted"])

    def test_missing_prerequisites_block(self):
        advance(self.conn, "paper-a", 1, b"one")
        result = assess_recovery(self.conn, "paper-a")
        self.assertEqual(len(result["reasons"]), 4)
        self.assertFalse(result["certified"])

    def test_complete_evidence_never_enables_execution(self):
        advance(self.conn, "paper-a", 1, b"one")
        result = assess_recovery(self.conn, "paper-a", True, True, True, True)
        self.assertEqual(result["status"], "evidence_consistent")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["entry_permitted"])
        self.assertFalse(result["certified"])

    def test_invalid_account_blocks(self):
        result = assess_recovery(self.conn, "")
        self.assertIn("checkpoint_integrity_failed", result["reasons"])
        self.assertFalse(result["execution_enabled"])


if __name__ == "__main__":
    unittest.main()
