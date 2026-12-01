import os
import unittest
from pathlib import Path
from decimal import Decimal
import psycopg
from psycopg import errors

class DisposableFillLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        assert os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")=="YES"
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        assert "@localhost:" in cls.url
        cls.conn=psycopg.connect(cls.url,connect_timeout=5)
        with cls.conn.cursor() as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
        cls.conn.commit()
    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
    def setUp(self):
        with self.conn.cursor() as c:
            c.execute("DELETE FROM intraday_paper.broker_fills_disposable")
        self.conn.commit()
    def insert(self,fill="fill1",account="paper-account",quantity="1.5",side="buy"):
        with self.conn.cursor() as c:
            c.execute("""INSERT INTO intraday_paper.broker_fills_disposable
                (account_id,fill_id,order_id,symbol,side,quantity,filled_at)
                VALUES (%s,%s,'order1','F',%s,%s,'2026-12-01T12:00:00Z')""",
                (account,fill,side,quantity))
        self.conn.commit()
    def test_insert_and_decimal_quantity(self):
        self.insert()
        with self.conn.cursor() as c:
            c.execute("SELECT quantity FROM intraday_paper.broker_fills_disposable")
            self.assertEqual(c.fetchone()[0],Decimal("1.5"))
    def test_duplicate_same_account_rejected(self):
        self.insert()
        with self.assertRaises(errors.UniqueViolation):
            self.insert()
        self.conn.rollback()
    def test_same_fill_different_accounts_allowed(self):
        self.insert()
        self.insert(account="other-paper-account")
    def test_zero_quantity_rejected(self):
        with self.assertRaises(errors.CheckViolation):self.insert(quantity="0")
        self.conn.rollback()
    def test_invalid_side_rejected(self):
        with self.assertRaises(errors.CheckViolation):self.insert(side="hold")
        self.conn.rollback()
    def test_negative_quantity_rejected(self):
        with self.assertRaises(errors.CheckViolation):self.insert(quantity="-1")
        self.conn.rollback()
    def test_persists_across_connection(self):
        self.insert()
        with psycopg.connect(self.url,connect_timeout=5) as other:
            with other.cursor() as c:
                c.execute("SELECT count(*) FROM intraday_paper.broker_fills_disposable")
                self.assertEqual(c.fetchone()[0],1)
if __name__=="__main__":unittest.main()
