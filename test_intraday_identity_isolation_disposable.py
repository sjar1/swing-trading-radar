"""Offline negative tests for role-bound identity. Not production identity certification."""
import os,unittest
from pathlib import Path
import psycopg
SCHEMA=Path("intraday_production_migration_candidate.sql").read_text()
POLICIES=Path("intraday_identity_isolation_disposable.sql").read_text()
class IdentityIsolation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.getenv("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.getenv("INTRADAY_PAPER_ORDERS")!="0":raise RuntimeError("disposable_only")
  cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
  if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   c.execute(SCHEMA);c.execute(POLICIES)
 @classmethod
 def tearDownClass(cls):
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   for role in ("intraday_identity_a","intraday_identity_b"):c.execute("DROP ROLE IF EXISTS "+role)
 def role(self,name,fn):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("SET ROLE "+name)
   return fn(c)
 def test_roles_have_no_bypass_login_or_superuser(self):
  with psycopg.connect(self.url) as c:
   rows=c.execute("SELECT rolcanlogin,rolbypassrls,rolsuper,rolinherit FROM pg_roles WHERE rolname IN ('intraday_identity_a','intraday_identity_b')").fetchall()
  self.assertEqual(rows,[(False,False,False,False)]*2)
 def test_role_a_cannot_insert_for_b(self):
  def attempt(c):
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    c.execute("""INSERT INTO intraday_paper.broker_fills(account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
    VALUES('account_b','f1','o','F','buy',1,10,now())""")
  self.role("intraday_identity_a",attempt)
 def test_role_a_can_insert_for_a(self):
  self.role("intraday_identity_a",lambda c:c.execute("""INSERT INTO intraday_paper.broker_fills(account_id,fill_id,order_id,symbol,side,quantity,price,filled_at)
    VALUES('account_a','f2','o','F','buy',1,10,now())"""))
 def test_role_b_cannot_see_a_fill(self):
  self.assertEqual(self.role("intraday_identity_b",lambda c:c.execute("SELECT count(*) FROM intraday_paper.broker_fills WHERE account_id='account_a'").fetchone()[0]),0)
 def test_caller_supplied_session_variable_cannot_impersonate(self):
  def attempt(c):
   c.execute("SELECT set_config('app.account_id','account_b',false)")
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    c.execute("""INSERT INTO intraday_paper.fill_checkpoint(account_id,sequence,fill_count)
    VALUES('account_b',1,0)""")
  self.role("intraday_identity_a",attempt)
 def test_no_unauthorized_checkpoint_update(self):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("INSERT INTO intraday_paper.fill_checkpoint(account_id,sequence,fill_count) VALUES('account_b',1,0)")
  self.assertEqual(self.role("intraday_identity_a",lambda c:c.execute("UPDATE intraday_paper.fill_checkpoint SET sequence=99 WHERE account_id='account_b'").rowcount),0)
 def test_role_cannot_modify_policy(self):
  def attempt(c):
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    c.execute("ALTER TABLE intraday_paper.broker_fills DISABLE ROW LEVEL SECURITY")
  self.role("intraday_identity_a",attempt)
 def test_no_role_membership(self):
  with psycopg.connect(self.url) as c:
   self.assertEqual(c.execute("""SELECT count(*) FROM pg_auth_members WHERE member IN
    (SELECT oid FROM pg_roles WHERE rolname IN ('intraday_identity_a','intraday_identity_b'))""").fetchone()[0],0)
if __name__=="__main__":unittest.main()
