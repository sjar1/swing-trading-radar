"""Read-only recovery SQL checks against disposable shared PostgreSQL."""
import unittest
import psycopg
DSN="host=localhost user=postgres password=postgres dbname=postgres"
class RecoveryReadOnly(unittest.TestCase):
 def setUp(self):
  self.conn=psycopg.connect(DSN)
  self.cur=self.conn.cursor()
  self.cur.execute("""INSERT INTO intraday_paper.sessions
   (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked)
   VALUES ('2026-12-09',5000,5000,5000,0,TRUE)""")
  self.cur.execute("""INSERT INTO intraday_paper.order_intents
   (client_order_id,session_date,symbol,strategy,reserved_risk,state)
   VALUES ('intraday-recovery-1','2026-12-09','AAPL','vwap_reclaim',5,'reserved'),
          ('intraday-recovery-2','2026-12-09','MSFT','vwap_reclaim',5,'accepted')""")
  self.cur.execute("""INSERT INTO intraday_paper.order_events
   (client_order_id,broker_order_id,broker_status,event_at,payload)
   VALUES ('intraday-recovery-2','broker-2','new','2026-12-09 15:00+00','{}'),
          ('intraday-recovery-2','broker-2','accepted','2026-12-09 15:01+00','{}')""")
  self.cur.execute("SET LOCAL ROLE intraday_paper_reader_test")
 def tearDown(self):
  self.conn.rollback()
  self.conn.close()
 def query(self,atomic=False):
  if atomic:
   self.cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
   self.cur.execute("""SELECT i.client_order_id,i.symbol,i.broker_order_id,i.state,
     e.id,e.broker_order_id,e.broker_status,e.event_at,e.payload
     FROM intraday_paper.order_intents i
     LEFT JOIN intraday_paper.order_events e ON e.client_order_id=i.client_order_id
     WHERE i.session_date=%s ORDER BY i.client_order_id,e.event_at,e.id LIMIT %s""",("2026-12-09",2001))
  else:
   self.cur.execute("SET TRANSACTION READ ONLY")
   self.cur.execute("""SELECT i.client_order_id,i.symbol,i.broker_order_id,i.state,
     e.id,e.broker_order_id,e.broker_status,e.event_at
     FROM intraday_paper.order_intents i
     LEFT JOIN intraday_paper.order_events e ON e.client_order_id=i.client_order_id
     WHERE i.session_date=%s ORDER BY i.client_order_id,e.event_at,e.id""",("2026-12-09",))
  return self.cur.fetchall()
 def test_event_audit_left_join(self):
  rows=self.query()
  self.assertEqual(len(rows),3)
  self.assertIsNone(rows[0][4])
  self.assertEqual([x[6] for x in rows[1:]],["new","accepted"])
 def test_atomic_snapshot_left_join(self):
  rows=self.query(atomic=True)
  self.assertEqual(len(rows),3)
  self.assertEqual(len(rows[0]),9)
 def test_no_cross_schema_read(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("SELECT * FROM swing_paper.positions")
 def test_no_session_read(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("SELECT * FROM intraday_paper.sessions")
 def test_no_intent_insert(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("""INSERT INTO intraday_paper.order_intents
     (client_order_id,session_date,symbol,strategy,reserved_risk,state)
     VALUES ('intraday-denied','2026-12-09','AAPL','vwap_reclaim',1,'reserved')""")
 def test_no_intent_update(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("UPDATE intraday_paper.order_intents SET state='accepted' WHERE client_order_id='intraday-recovery-1'")
 def test_no_event_delete(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("DELETE FROM intraday_paper.order_events")
 def test_no_event_insert(self):
  with self.assertRaises(psycopg.errors.InsufficientPrivilege):
   self.cur.execute("""INSERT INTO intraday_paper.order_events
     (client_order_id,broker_status,event_at) VALUES ('intraday-recovery-1','new',now())""")
if __name__=="__main__":unittest.main()
