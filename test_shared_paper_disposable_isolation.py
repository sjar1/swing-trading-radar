"""Negative isolation tests on disposable PostgreSQL only."""
import os,unittest,psycopg
CONN=dict(host="localhost",user="postgres",password="postgres",dbname="postgres")
def run(role,sql):
 with psycopg.connect(**CONN) as c:
  with c.cursor() as q:
   q.execute("SET ROLE "+role)
   q.execute(sql)
   if q.description:return q.fetchall()
class Isolation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("SHARED_ISOLATION_DISPOSABLE")!="YES":
   raise RuntimeError("BLOCKED: disposable-only test")
 def test_intraday_cannot_read_swing(self):
  with self.assertRaises(psycopg.Error):run("intraday_paper_test","SELECT * FROM swing_paper.positions")
 def test_intraday_cannot_write_swing(self):
  with self.assertRaises(psycopg.Error):run("intraday_paper_test","INSERT INTO swing_paper.positions VALUES (2,'RIOT')")
 def test_swing_cannot_read_intraday(self):
  with self.assertRaises(psycopg.Error):run("swing_paper_test","SELECT * FROM intraday_paper.order_intents")
 def test_swing_cannot_write_intraday(self):
  with self.assertRaises(psycopg.Error):run("swing_paper_test","INSERT INTO intraday_paper.sessions(session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision) VALUES ('2026-12-01',5000,5000,5000,0,true,0)")
 def test_intraday_can_use_own_schema(self):
  self.assertEqual(run("intraday_paper_test","SELECT count(*) FROM intraday_paper.order_intents"),[(0,)])
 def test_swing_can_use_own_schema(self):
  self.assertEqual(run("swing_paper_test","SELECT symbol FROM swing_paper.positions"),[("F",)])
 def test_no_bypass_or_cross_grants(self):
  with psycopg.connect(**CONN) as c:
   with c.cursor() as q:
    for role in ("intraday_paper_test","swing_paper_test"):
     q.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=%s",(role,))
     self.assertEqual(q.fetchone(),(False,False))
    q.execute("SELECT has_schema_privilege('intraday_paper_test','swing_paper','USAGE'),has_schema_privilege('swing_paper_test','intraday_paper','USAGE')")
    self.assertEqual(q.fetchone(),(False,False))
if __name__=="__main__":unittest.main()
