"""Actual durable reservation/ack SQL patterns on disposable shared PostgreSQL."""
import unittest
import psycopg
DSN="host=localhost user=postgres password=postgres dbname=postgres"
class DurableSQL(unittest.TestCase):
 def setUp(self):
  self.conn=psycopg.connect(DSN)
  self.cur=self.conn.cursor()
  self.cur.execute("SET LOCAL ROLE intraday_paper_test")
  self.cur.execute("""INSERT INTO intraday_paper.sessions
   (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked)
   VALUES ('2026-12-07',5000,5000,5000,0,TRUE)""")
 def tearDown(self):
  self.conn.rollback()
  self.conn.close()
 def reserve(self):
  self.cur.execute("SELECT trading_blocked FROM intraday_paper.sessions WHERE session_date=%s FOR UPDATE",("2026-12-07",))
  self.assertEqual(self.cur.fetchone(),(True,))
  self.cur.execute("SELECT COUNT(*) FROM intraday_paper.order_intents WHERE session_date=%s",("2026-12-07",))
  self.assertEqual(self.cur.fetchone()[0],0)
  self.cur.execute("""INSERT INTO intraday_paper.order_intents
   (client_order_id,session_date,symbol,strategy,reserved_risk,state)
   VALUES (%s,%s,%s,%s,%s,'reserved')""",
   ("intraday-disposable-1","2026-12-07","AAPL","opening_range_breakout",5))
 def test_reservation_sql(self):
  self.reserve()
 def test_ack_sql(self):
  self.reserve()
  self.cur.execute("SELECT broker_order_id,state FROM intraday_paper.order_intents WHERE client_order_id=%s FOR UPDATE",("intraday-disposable-1",))
  self.assertEqual(self.cur.fetchone(),(None,"reserved"))
  self.cur.execute("SELECT broker_order_id,broker_status FROM intraday_paper.order_events WHERE client_order_id=%s FOR UPDATE",("intraday-disposable-1",))
  self.assertEqual(self.cur.fetchall(),[])
  self.cur.execute("UPDATE intraday_paper.order_intents SET broker_order_id=%s,updated_at=now() WHERE client_order_id=%s",("broker-disposable-1","intraday-disposable-1"))
  self.cur.execute("""INSERT INTO intraday_paper.order_events
   (client_order_id,broker_order_id,broker_status,event_at,payload)
   VALUES (%s,%s,%s,now(),%s::jsonb)
   ON CONFLICT (client_order_id,broker_order_id,broker_status,event_at) DO NOTHING""",
   ("intraday-disposable-1","broker-disposable-1","accepted","{}"))
  self.cur.execute("SELECT COUNT(*) FROM intraday_paper.order_events WHERE client_order_id=%s",("intraday-disposable-1",))
  self.assertEqual(self.cur.fetchone()[0],1)
 def test_no_swing_read(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("SELECT * FROM swing_paper.positions")
 def test_no_swing_write(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("UPDATE swing_paper.positions SET symbol='X' WHERE id=1")
 def test_no_event_delete(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("DELETE FROM intraday_paper.order_events")
 def test_no_session_delete(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("DELETE FROM intraday_paper.sessions")
 def test_no_sequence_update(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("SELECT setval('intraday_paper.order_events_id_seq',500)")
if __name__=="__main__":unittest.main()
