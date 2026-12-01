"""Disposable equity-monitor SQL transaction and risk-state regression."""
import unittest
from datetime import datetime,timezone
import psycopg
DSN="host=localhost user=postgres password=postgres dbname=postgres"
class EquitySQL(unittest.TestCase):
 def setUp(self):
  self.conn=psycopg.connect(DSN)
  self.cur=self.conn.cursor()
  self.cur.execute("SET LOCAL ROLE intraday_paper_test")
  self.cur.execute("""INSERT INTO intraday_paper.sessions
    (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked)
    VALUES ('2026-12-08',5000,5000,5000,0,TRUE)""")
  self.cur.execute("""INSERT INTO intraday_paper.equity_samples(session_date,sampled_at,equity)
    VALUES ('2026-12-08','2026-12-08 14:00:00+00',5000)""")
 def tearDown(self):
  self.conn.rollback()
  self.conn.close()
 def observe(self,sampled_at,equity,peak,drawdown,revision):
  self.cur.execute("""SELECT prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision
    FROM intraday_paper.sessions WHERE session_date=%s FOR UPDATE""",("2026-12-08",))
  prior,old_peak,last,old_dd,blocked,old_rev=self.cur.fetchone()
  self.assertEqual(old_rev,revision)
  self.assertTrue(blocked)
  self.cur.execute("SELECT max(sampled_at) FROM intraday_paper.equity_samples WHERE session_date=%s",("2026-12-08",))
  latest=self.cur.fetchone()[0]
  if sampled_at<=latest:raise ValueError("stale_or_duplicate_equity_sample")
  self.cur.execute("""INSERT INTO intraday_paper.equity_samples (session_date,sampled_at,equity)
    VALUES (%s,%s,%s)""",("2026-12-08",sampled_at,equity))
  self.cur.execute("""UPDATE intraday_paper.sessions SET peak_equity=%s,last_equity=%s,drawdown=%s,
    trading_blocked=%s,revision=%s,updated_at=now() WHERE session_date=%s""",
    (peak,equity,drawdown,True,revision+1,"2026-12-08"))
 def test_equity_update_and_revision(self):
  self.observe(datetime(2026,12,8,15,tzinfo=timezone.utc),4990,5000,10,0)
  self.cur.execute("SELECT last_equity,drawdown,trading_blocked,revision FROM intraday_paper.sessions WHERE session_date='2026-12-08'")
  self.assertEqual(self.cur.fetchone(),(4990,10,True,1))
 def test_monotonic_revision_second_sample(self):
  self.observe(datetime(2026,12,8,15,tzinfo=timezone.utc),4990,5000,10,0)
  self.observe(datetime(2026,12,8,16,tzinfo=timezone.utc),4995,5000,10,1)
  self.cur.execute("SELECT revision,drawdown,trading_blocked FROM intraday_paper.sessions WHERE session_date='2026-12-08'")
  self.assertEqual(self.cur.fetchone(),(2,10,True))
 def test_stale_sample_rejected(self):
  with self.assertRaisesRegex(ValueError,"stale_or_duplicate"):
   self.observe(datetime(2026,12,8,13,tzinfo=timezone.utc),4990,5000,10,0)
 def test_duplicate_sample_rejected(self):
  with self.assertRaisesRegex(ValueError,"stale_or_duplicate"):
   self.observe(datetime(2026,12,8,14,tzinfo=timezone.utc),4990,5000,10,0)
 def test_no_equity_delete(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("DELETE FROM intraday_paper.equity_samples")
 def test_no_swing_access(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("SELECT * FROM swing_paper.positions")
if __name__=="__main__":unittest.main()
