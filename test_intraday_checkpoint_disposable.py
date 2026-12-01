"""Disposable PostgreSQL constraints for fill checkpoint and replay receipts."""
import os
import unittest
from pathlib import Path
import psycopg


class CheckpointDisposableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE") != "YES":
            raise RuntimeError("disposable_only")
        if os.environ.get("INTRADAY_PAPER_ORDERS") != "0":
            raise RuntimeError("orders_must_be_disabled")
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

    def test_checkpoint_rejects_negative_sequence(self):
        with self.assertRaises(psycopg.errors.CheckViolation):
            with self.conn.cursor() as cur:
                cur.execute("INSERT INTO intraday_paper.fill_checkpoint_disposable(account_id,sequence,fill_count) VALUES ('paper-a',-1,0)")

    def test_checkpoint_is_account_scoped(self):
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO intraday_paper.fill_checkpoint_disposable(account_id,sequence,fill_count) VALUES ('paper-a',1,1),('paper-b',1,1)")
            cur.execute("SELECT count(*) FROM intraday_paper.fill_checkpoint_disposable")
            self.assertEqual(cur.fetchone()[0], 2)

    def test_duplicate_receipt_sequence_is_rejected(self):
        digest = "a" * 64
        with self.conn.cursor() as cur:
            cur.execute("INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable(account_id,sequence,batch_digest) VALUES (%s,%s,%s)", ("paper-a",1,digest))
        with self.assertRaises(psycopg.errors.UniqueViolation):
            with self.conn.cursor() as cur:
                cur.execute("INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable(account_id,sequence,batch_digest) VALUES (%s,%s,%s)", ("paper-a",1,"b"*64))

    def test_receipt_digest_and_sequence_constraints(self):
        for sequence, digest in [(0,"a"*64),(1,"bad")]:
            with self.subTest(sequence=sequence,digest=digest):
                with self.assertRaises(psycopg.errors.CheckViolation):
                    with self.conn.cursor() as cur:
                        cur.execute("INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable(account_id,sequence,batch_digest) VALUES (%s,%s,%s)", ("paper-a",sequence,digest))


if __name__ == "__main__":
    unittest.main()
