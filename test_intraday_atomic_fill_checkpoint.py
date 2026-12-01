"""Disposable PostgreSQL end-to-end fill+checkpoint atomicity tests."""
import os
from pathlib import Path
import unittest
from concurrent.futures import ThreadPoolExecutor
import psycopg
from intraday_atomic_fill_checkpoint import ingest_checkpointed
from intraday_checkpoint_advancement import CheckpointBlocked


def fill(fid="f1", qty="1"):
    return {"id": fid, "order_id": "o1", "symbol": "F", "side": "buy",
            "qty": qty, "price": "10", "transaction_time": "2026-12-01T15:00:00Z",
            "activity_type": "FILL"}


class AtomicFillCheckpointTests(unittest.TestCase):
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
            cur.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
            cur.execute(Path("intraday_fill_checkpoint_disposable.sql").read_text())

    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as cur:
            cur.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
        cls.conn.close()

    def setUp(self):
        with self.conn.cursor() as cur:
            cur.execute("TRUNCATE intraday_paper.broker_fills_disposable, intraday_paper.fill_checkpoint_receipts_disposable, intraday_paper.fill_checkpoint_disposable")

    def counts(self):
        with self.conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM intraday_paper.broker_fills_disposable")
            fills = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM intraday_paper.fill_checkpoint_receipts_disposable")
            receipts = cur.fetchone()[0]
            return fills, receipts

    def test_commit_both_and_identical_replay(self):
        self.assertEqual(ingest_checkpointed(self.conn,"paper-a",1,[fill()])["status"],"advanced")
        self.assertEqual(self.counts(),(1,1))
        self.assertEqual(ingest_checkpointed(self.conn,"paper-a",1,[fill()])["status"],"already_applied")
        self.assertEqual(self.counts(),(1,1))

    def test_crash_after_fills_rolls_back_both(self):
        with self.assertRaises(RuntimeError):
            ingest_checkpointed(self.conn,"paper-a",1,[fill()],fail_after_fills=True)
        self.assertEqual(self.counts(),(0,0))
        with psycopg.connect(self.url,connect_timeout=5) as restarted:
            self.assertEqual(ingest_checkpointed(restarted,"paper-a",1,[fill()])["status"],"advanced")
        self.assertEqual(self.counts(),(1,1))

    def test_changed_replay_rejected_without_writes(self):
        ingest_checkpointed(self.conn,"paper-a",1,[fill()])
        with self.assertRaises(CheckpointBlocked):
            ingest_checkpointed(self.conn,"paper-a",1,[fill(qty="2")])
        self.assertEqual(self.counts(),(1,1))

    def test_sequence_gap_rolls_back_new_fill(self):
        with self.assertRaises(CheckpointBlocked):
            ingest_checkpointed(self.conn,"paper-a",2,[fill()])
        self.assertEqual(self.counts(),(0,0))

    def test_separate_accounts(self):
        ingest_checkpointed(self.conn,"paper-a",1,[fill()])
        ingest_checkpointed(self.conn,"paper-b",1,[fill()])
        self.assertEqual(self.counts(),(2,2))


    def test_invalid_inputs_leave_database_unchanged(self):
        for account, sequence, activities in [
            ("", 1, [fill()]),
            ("paper-a", 0, [fill()]),
            ("paper-a", True, [fill()]),
            ("paper-a", 1, {"not": "a list"}),
            ("paper-a", 1, [float("nan")]),
        ]:
            with self.subTest(account=account, sequence=sequence):
                with self.assertRaises(CheckpointBlocked):
                    ingest_checkpointed(self.conn, account, sequence, activities)
        self.assertEqual(self.counts(), (0, 0))

    def test_concurrent_identical_worker_replay_is_serialized(self):
        def worker(_):
            with psycopg.connect(self.url, connect_timeout=5) as conn:
                return ingest_checkpointed(conn, "paper-a", 1, [fill()])["status"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, range(2)))
        self.assertEqual(sorted(results), ["advanced", "already_applied"])
        self.assertEqual(self.counts(), (1, 1))

    def test_concurrent_conflicting_worker_replay_rejected(self):
        def worker(qty):
            with psycopg.connect(self.url, connect_timeout=5) as conn:
                try:
                    return ingest_checkpointed(conn, "paper-a", 1, [fill(qty=qty)])["status"]
                except CheckpointBlocked:
                    return "blocked"
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(worker, ["1", "2"]))
        self.assertEqual(sorted(results), ["advanced", "blocked"])
        self.assertEqual(self.counts(), (1, 1))


if __name__ == "__main__":
    unittest.main()
