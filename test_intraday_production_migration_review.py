"""Review-only candidate SQL tests; local disposable PostgreSQL only."""
import os
from pathlib import Path
import unittest
import psycopg

SQL=Path("intraday_production_migration_candidate.sql").read_text()
class MigrationReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_only")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
    def setUp(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
    def tearDown(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
    def test_no_destructive_sql_or_grants(self):
        import re
        stripped=re.sub(r"--[^\n]*","",SQL).upper()
        for token in ("DROP ","TRUNCATE ","DELETE ","UPDATE ","GRANT ","ALTER ROLE","CREATE ROLE"):
            self.assertNotIn(token,stripped)
    def test_candidate_tables_exist(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute(SQL)
            names={r[0] for r in c.execute("SELECT tablename FROM pg_tables WHERE schemaname='intraday_paper'")}
        self.assertEqual(names,{"broker_fills","fill_checkpoint","fill_checkpoint_receipts","heartbeat_replay_watermarks"})
    def test_idempotent_ddl(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute(SQL);c.execute(SQL)
    def test_price_required_and_positive(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute(SQL)
            args=("a","f","o","F","buy","1","2026-12-01T15:00:00Z")
            with self.assertRaises(psycopg.errors.NotNullViolation):
                c.execute("INSERT INTO intraday_paper.broker_fills(account_id,fill_id,order_id,symbol,side,quantity,filled_at) VALUES (%s,%s,%s,%s,%s,%s,%s)",args)
            with self.assertRaises(psycopg.errors.CheckViolation):
                c.execute("INSERT INTO intraday_paper.broker_fills(account_id,fill_id,order_id,symbol,side,quantity,price,filled_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",args[:6]+("0",args[6]))
    def test_receipt_digest_constraint(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute(SQL)
            with self.assertRaises(psycopg.errors.CheckViolation):
                c.execute("INSERT INTO intraday_paper.fill_checkpoint_receipts VALUES ('a',1,'bad')")
    def test_no_public_table_privileges(self):
        with psycopg.connect(self.url,autocommit=True) as c:
            c.execute(SQL)
            grants=c.execute("""SELECT count(*) FROM information_schema.role_table_grants
                WHERE table_schema='intraday_paper' AND grantee='PUBLIC'""").fetchone()[0]
            self.assertEqual(grants,0)
if __name__=="__main__":unittest.main()
