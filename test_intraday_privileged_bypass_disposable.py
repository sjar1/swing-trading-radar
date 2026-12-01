"""Disposable-only negative tests: privileged bypass and fail-closed unprivileged identity."""
import os
from pathlib import Path
import unittest
import psycopg
SCHEMA=Path("intraday_production_migration_candidate.sql").read_text()
RLS=Path("intraday_account_isolation_disposable.sql").read_text()
BYPASS=Path("intraday_privileged_bypass_disposable.sql").read_text()
class BypassReview(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise RuntimeError("disposable_only")
  cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
  if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   c.execute(SCHEMA);c.execute(RLS);c.execute(BYPASS)
   for account in ("account_a","account_b"):
    c.execute("""INSERT INTO intraday_paper.broker_fills(account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
     VALUES (%s,'fill','order','F','buy',1,10,'2026-12-01T15:00:00Z')""",(account,))
 @classmethod
 def tearDownClass(cls):
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   for role in ("intraday_test_account_a","intraday_test_account_b","intraday_test_bypass","intraday_test_unprivileged"):
    c.execute("DROP ROLE IF EXISTS "+role)
 def role_query(self,role,query):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("SET ROLE "+role)
   return c.execute(query).fetchall()
 def test_bypass_role_can_see_both_accounts_and_is_blocker(self):
  rows=self.role_query("intraday_test_bypass","SELECT account_id FROM intraday_paper.broker_fills ORDER BY account_id")
  self.assertEqual(rows,[("account_a",),("account_b",)])
 def test_unprivileged_role_cannot_see_any_account(self):
  self.assertEqual(self.role_query("intraday_test_unprivileged","SELECT account_id FROM intraday_paper.broker_fills"),[])
 def test_account_a_role_still_isolated(self):
  self.assertEqual(self.role_query("intraday_test_account_a","SELECT account_id FROM intraday_paper.broker_fills"),[("account_a",)])
 def test_bypass_attribute_is_detectable(self):
  with psycopg.connect(self.url) as c:
   self.assertTrue(c.execute("SELECT rolbypassrls FROM pg_roles WHERE rolname='intraday_test_bypass'").fetchone()[0])
 def test_owner_and_superuser_are_not_certified(self):
  with psycopg.connect(self.url) as c:
   owner=c.execute("""SELECT pg_get_userbyid(relowner) FROM pg_class
    WHERE oid='intraday_paper.broker_fills'::regclass""").fetchone()[0]
   self.assertEqual(owner,"ledger_test")
   self.assertTrue(c.execute("SELECT rolsuper FROM pg_roles WHERE rolname=%s",(owner,)).fetchone()[0])
 def test_rls_force_flag_present(self):
  with psycopg.connect(self.url) as c:
   flags=c.execute("""SELECT relrowsecurity,relforcerowsecurity FROM pg_class
    WHERE oid='intraday_paper.broker_fills'::regclass""").fetchone()
   self.assertEqual(flags,(True,True))
if __name__=="__main__":unittest.main()
