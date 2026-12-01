"""Disposable-only independent integrity audit negative-case integration tests."""
import os
import unittest
from pathlib import Path
import psycopg
from intraday_fill_checkpoint_disposable import ingest_checkpoint
from intraday_disposable_integrity_audit import audit

def fill(fid,qty="1"):
    return {"id":fid,"order_id":"order-"+fid,"symbol":"F","side":"buy",
            "qty":qty,"price":"10","transaction_time":"2026-12-01T15:00:00Z",
            "activity_type":"FILL"}

class IntegrityAuditTests(unittest.TestCase):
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
    def ingest(self,activities,seq=1,account="a"):
        with psycopg.connect(self.url,autocommit=True) as c:
            ingest_checkpoint(c,account,activities,seq)
    def check(self,activities,seq=1,account="a"):
        with psycopg.connect(self.url,autocommit=True) as c:
            return audit(c,account,activities,expected_sequence=seq)
    def test_matching_snapshot_still_not_certified(self):
        self.ingest([fill("f1")])
        r=self.check([fill("f1")])
        self.assertEqual(r["missing_fill_ids"],[])
        self.assertFalse(r["independent_reconciliation_verified"])
        self.assertFalse(r["execution_enabled"])
        self.assertIn("broker_snapshot_provenance_unverified",r["blockers"])
    def test_missing_ledger_fill_detected(self):
        self.ingest([fill("f1")])
        r=self.check([fill("f1"),fill("f2")])
        self.assertEqual(r["missing_fill_ids"],["f2"])
    def test_unexpected_ledger_fill_detected(self):
        self.ingest([fill("f1"),fill("f2")])
        r=self.check([fill("f1")])
        self.assertEqual(r["unexpected_fill_ids"],["f2"])
    def test_mismatched_fill_detected(self):
        self.ingest([fill("f1")])
        r=self.check([fill("f1","2")])
        self.assertEqual(r["mismatched_fill_ids"],["f1"])
    def test_checkpoint_count_corruption_detected(self):
        self.ingest([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("UPDATE intraday_paper.fill_checkpoint_disposable SET fill_count=99 WHERE account_id='a'")
        self.assertIn("checkpoint_fill_count_mismatch",self.check([fill("f1")])["blockers"])
    def test_checkpoint_sequence_mismatch_detected(self):
        self.ingest([fill("f1")])
        self.assertIn("checkpoint_sequence_mismatch",self.check([fill("f1")],seq=2)["blockers"])
    def test_missing_checkpoint_detected(self):
        self.ingest([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("DELETE FROM intraday_paper.fill_checkpoint_disposable WHERE account_id='a'")
        self.assertIn("checkpoint_missing",self.check([fill("f1")])["blockers"])
    def test_other_account_cannot_mask_missing_fill(self):
        self.ingest([fill("f1")],account="b")
        r=self.check([fill("f1")],account="a")
        self.assertEqual(r["missing_fill_ids"],["f1"])
        self.assertIn("checkpoint_missing",r["blockers"])
    def test_duplicate_broker_snapshot_blocked(self):
        self.ingest([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(ValueError):
                audit(c,"a",[fill("f1"),fill("f1")])
    def test_unverifiable_completeness_cannot_be_asserted(self):
        self.ingest([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            with self.assertRaises(ValueError):
                audit(c,"a",[fill("f1")],broker_complete=True)
    def test_audit_performs_no_writes(self):
        self.ingest([fill("f1")])
        with psycopg.connect(self.url,autocommit=True) as c:
            before=c.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable").fetchall()
            r=audit(c,"a",[fill("f1")])
            after=c.execute("SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable").fetchall()
        self.assertEqual(before,after)
        self.assertEqual(r["database_writes"],0)
if __name__=="__main__":unittest.main()
