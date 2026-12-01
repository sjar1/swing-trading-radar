"""Disposable SQL access checks for feature-branch bootstrap/preflight operations."""
import os,unittest
import psycopg
DSN="host=localhost user=postgres password=postgres dbname=postgres"
class RuntimeSqlPermissions(unittest.TestCase):
 def run_as(self,role,sql,params=(),expect_allowed=True):
  with psycopg.connect(DSN) as conn:
   with conn.cursor() as c:
    c.execute("SET LOCAL ROLE "+role)
    try:
     c.execute(sql,params)
     if not expect_allowed:self.fail("Unexpected SQL privilege granted: "+role)
     return c.fetchall() if c.description else None
    except psycopg.errors.InsufficientPrivilege:
     if expect_allowed:raise
     return None
 def test_bootstrap_advisory_lock(self):
  self.run_as("intraday_paper_test","SELECT pg_advisory_xact_lock(461919,20261201)")
 def test_bootstrap_session_lookup(self):
  self.run_as("intraday_paper_test","SELECT 1 FROM intraday_paper.sessions WHERE session_date=%s",("2026-12-01",))
 def test_preflight_session_columns(self):
  self.run_as("intraday_paper_test","SELECT prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision FROM intraday_paper.sessions WHERE session_date=%s",("2026-12-01",))
 def test_preflight_intents(self):
  self.run_as("intraday_paper_test","SELECT client_order_id FROM intraday_paper.order_intents WHERE session_date=%s",("2026-12-01",))
 def test_bootstrap_insert_session_with_revision(self):
  # The actual feature bootstrap omits revision, while observed disposable DDL
  # requires NOT NULL without a default. Test a minimally corrected insert.
  self.run_as("intraday_paper_test","INSERT INTO intraday_paper.sessions (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision) VALUES (%s,5000,5000,5000,0,TRUE,0)",("2026-12-02",))
 def test_bootstrap_equity_sample(self):
  with psycopg.connect(DSN) as conn:
   with conn.cursor() as c:
    c.execute("SET LOCAL ROLE intraday_paper_test")
    c.execute("INSERT INTO intraday_paper.sessions (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision) VALUES ('2026-12-03',5000,5000,5000,0,TRUE,0)")
    c.execute("INSERT INTO intraday_paper.equity_samples(session_date,sampled_at,equity) VALUES ('2026-12-03',now(),5000)")
 def test_bootstrap_omitted_revision_uses_verified_default(self):
  with psycopg.connect(DSN) as conn:
   with conn.cursor() as c:
    c.execute("SET LOCAL ROLE intraday_paper_test")
    c.execute("INSERT INTO intraday_paper.sessions (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked) VALUES ('2026-12-04',5000,5000,5000,0,TRUE)")
    c.execute("SELECT revision FROM intraday_paper.sessions WHERE session_date='2026-12-04'")
    self.assertEqual(c.fetchone()[0],0)
 def test_disallow_cross_schema(self):
  self.run_as("intraday_paper_test","SELECT * FROM swing_paper.positions",expect_allowed=False)
 def test_disallow_destructive_sql(self):
  self.run_as("intraday_paper_test","DELETE FROM intraday_paper.sessions WHERE session_date='2026-12-01'",expect_allowed=False)
 def test_disallow_schema_create(self):
  self.run_as("intraday_paper_test","CREATE TABLE intraday_paper.forbidden(x int)",expect_allowed=False)
if __name__=="__main__":unittest.main()
