"""Disposable RLS cross-account attack tests, not production certification."""
import os
from pathlib import Path
import unittest
import psycopg
SCHEMA=Path("intraday_production_migration_candidate.sql").read_text()
POLICIES=Path("intraday_account_isolation_disposable.sql").read_text()
class Isolation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise RuntimeError("disposable_only")
  cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
  if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   c.execute(SCHEMA)
   c.execute(POLICIES)
 @classmethod
 def tearDownClass(cls):
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   c.execute("DROP ROLE IF EXISTS intraday_test_account_a")
   c.execute("DROP ROLE IF EXISTS intraday_test_account_b")
 def setUp(self):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("TRUNCATE intraday_paper.broker_fills,intraday_paper.fill_checkpoint")
   for acct in ("account_a","account_b"):
    c.execute("""INSERT INTO intraday_paper.broker_fills
     (account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
     VALUES (%s,'fill','order','F','buy',1,10,'2026-12-01T15:00:00Z')""",(acct,))
    c.execute("INSERT INTO intraday_paper.fill_checkpoint(account_id,sequence,fill_count) VALUES (%s,1,1)",(acct,))
 def as_role(self,role,fn):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("SET ROLE "+role)
   return fn(c)
 def test_a_reads_only_a_fills(self):
  self.assertEqual(self.as_role("intraday_test_account_a",lambda c:c.execute("SELECT account_id FROM intraday_paper.broker_fills").fetchall()),[("account_a",)])
 def test_b_reads_only_b_checkpoints(self):
  self.assertEqual(self.as_role("intraday_test_account_b",lambda c:c.execute("SELECT account_id FROM intraday_paper.fill_checkpoint").fetchall()),[("account_b",)])
 def test_a_cannot_update_b_fill(self):
  result=self.as_role("intraday_test_account_a",lambda c:c.execute("UPDATE intraday_paper.broker_fills SET price=99 WHERE account_id='account_b'").rowcount)
  self.assertEqual(result,0)
 def test_b_cannot_delete_a_checkpoint(self):
  result=self.as_role("intraday_test_account_b",lambda c:c.execute("DELETE FROM intraday_paper.fill_checkpoint WHERE account_id='account_a'").rowcount)
  self.assertEqual(result,0)
 def test_a_cannot_insert_b_fill(self):
  def attempt(c):
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    c.execute("""INSERT INTO intraday_paper.broker_fills
     (account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
     VALUES ('account_b','foreign','o','F','buy',1,10,'2026-12-01T15:00:00Z')""")
  self.as_role("intraday_test_account_a",attempt)
 def test_b_cannot_reassign_checkpoint_to_a(self):
  def attempt(c):
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    c.execute("UPDATE intraday_paper.fill_checkpoint SET account_id='account_a' WHERE account_id='account_b'")
  self.as_role("intraday_test_account_b",attempt)
 def test_roles_have_no_login(self):
  with psycopg.connect(self.url) as c:
   rows=c.execute("SELECT rolcanlogin FROM pg_roles WHERE rolname IN ('intraday_test_account_a','intraday_test_account_b')").fetchall()
  self.assertEqual(rows,[(False,),(False,)])
 def test_b_can_update_own_checkpoint(self):
  count=self.as_role("intraday_test_account_b",lambda c:c.execute("UPDATE intraday_paper.fill_checkpoint SET sequence=2 WHERE account_id='account_b'").rowcount)
  self.assertEqual(count,1)
if __name__=="__main__":unittest.main()
