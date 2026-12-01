"""Disposable-only schema drift and role permission regression tests."""
import os
from pathlib import Path
import unittest
import psycopg
from intraday_production_schema_guard import inspect
SCHEMA=Path("intraday_production_migration_candidate.sql").read_text()
ACCESS=Path("intraday_production_access_candidate.sql").read_text()
class GuardTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise RuntimeError("disposable_only")
  cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
  if "@localhost:" not in cls.url:raise RuntimeError("localhost_only")
 @classmethod
 def tearDownClass(cls):
  with psycopg.connect(cls.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   for role in ("intraday_fill_writer","intraday_checkpoint_writer","intraday_auditor"):
    c.execute("DROP ROLE IF EXISTS "+role)
 def setUp(self):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
   c.execute(SCHEMA)
 def test_baseline_structure(self):
  with psycopg.connect(self.url) as c:self.assertTrue(inspect(c)["compatible"])
 def test_missing_column_blocks(self):
  with psycopg.connect(self.url,autocommit=True) as c:c.execute("ALTER TABLE intraday_paper.broker_fills DROP COLUMN price")
  with psycopg.connect(self.url) as c:self.assertIn("missing_column:broker_fills.price",inspect(c)["errors"])
 def test_type_drift_blocks(self):
  with psycopg.connect(self.url,autocommit=True) as c:c.execute("ALTER TABLE intraday_paper.broker_fills ALTER COLUMN symbol TYPE varchar(100)")
  with psycopg.connect(self.url) as c:self.assertIn("incompatible_column:broker_fills.symbol",inspect(c)["errors"])
 def test_unexpected_table_blocks(self):
  with psycopg.connect(self.url,autocommit=True) as c:c.execute("CREATE TABLE intraday_paper.unexpected(id int)")
  with psycopg.connect(self.url) as c:self.assertIn("unexpected_tables",inspect(c)["errors"])
 def test_roles_do_not_login_and_have_scoped_permissions(self):
  with psycopg.connect(self.url,autocommit=True) as c:
   c.execute(ACCESS)
   roles=c.execute("""SELECT rolname,rolcanlogin FROM pg_roles WHERE rolname LIKE 'intraday_%'""").fetchall()
   self.assertEqual(len(roles),3)
   self.assertTrue(all(not x[1] for x in roles))
   self.assertTrue(c.execute("SELECT has_table_privilege('intraday_fill_writer','intraday_paper.broker_fills','INSERT')").fetchone()[0])
   self.assertFalse(c.execute("SELECT has_table_privilege('intraday_fill_writer','intraday_paper.broker_fills','SELECT')").fetchone()[0])
   self.assertFalse(c.execute("SELECT has_table_privilege('intraday_fill_writer','intraday_paper.broker_fills','UPDATE')").fetchone()[0])
   self.assertTrue(c.execute("SELECT has_table_privilege('intraday_auditor','intraday_paper.broker_fills','SELECT')").fetchone()[0])
   self.assertFalse(c.execute("SELECT has_table_privilege('intraday_auditor','intraday_paper.broker_fills','INSERT')").fetchone()[0])
   self.assertFalse(c.execute("SELECT has_table_privilege('intraday_checkpoint_writer','intraday_paper.broker_fills','INSERT')").fetchone()[0])
 def test_no_role_grants_to_public(self):
  self.assertNotIn("TO PUBLIC",ACCESS.upper().replace("FROM PUBLIC",""))
if __name__=="__main__":unittest.main()
