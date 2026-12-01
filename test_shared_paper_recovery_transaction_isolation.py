"""Actual repeatable-read read-only recovery transaction semantics on disposable PG."""
import unittest
import psycopg
DSN="host=localhost user=postgres password=postgres dbname=postgres"
DAY="2026-12-10"
class RecoverySnapshotTransaction(unittest.TestCase):
 def setUp(self):
  with psycopg.connect(DSN) as conn:
   conn.execute("""INSERT INTO intraday_paper.sessions
     (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked)
     VALUES (%s,5000,5000,5000,0,TRUE)""",(DAY,))
   conn.execute("""INSERT INTO intraday_paper.order_intents
     (client_order_id,session_date,symbol,strategy,reserved_risk,state)
     VALUES ('intraday-snapshot-1',%s,'AAPL','vwap_reclaim',5,'reserved')""",(DAY,))
 def tearDown(self):
  with psycopg.connect(DSN) as conn:
   conn.execute("DELETE FROM intraday_paper.order_events WHERE client_order_id LIKE 'intraday-snapshot-%'")
   conn.execute("DELETE FROM intraday_paper.order_intents WHERE session_date=%s",(DAY,))
   conn.execute("DELETE FROM intraday_paper.sessions WHERE session_date=%s",(DAY,))
 def test_repeatable_read_snapshot_stable_during_concurrent_commit(self):
  with psycopg.connect(DSN) as reader:
   with reader.cursor() as c:
    c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    c.execute("SET LOCAL ROLE intraday_paper_reader_test")
    c.execute("SELECT count(*) FROM intraday_paper.order_intents WHERE session_date=%s",(DAY,))
    self.assertEqual(c.fetchone()[0],1)
    with psycopg.connect(DSN) as writer:
     writer.execute("""INSERT INTO intraday_paper.order_intents
      (client_order_id,session_date,symbol,strategy,reserved_risk,state)
      VALUES ('intraday-snapshot-2',%s,'MSFT','vwap_reclaim',5,'reserved')""",(DAY,))
    c.execute("SELECT count(*) FROM intraday_paper.order_intents WHERE session_date=%s",(DAY,))
    self.assertEqual(c.fetchone()[0],1)
  with psycopg.connect(DSN) as fresh:
   fresh.execute("SET TRANSACTION READ ONLY")
   fresh.execute("SET LOCAL ROLE intraday_paper_reader_test")
   self.assertEqual(fresh.execute("SELECT count(*) FROM intraday_paper.order_intents WHERE session_date=%s",(DAY,)).fetchone()[0],2)
 def test_read_only_transaction_blocks_writer_even_with_writer_role(self):
  with psycopg.connect(DSN) as conn:
   conn.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
   conn.execute("SET LOCAL ROLE intraday_paper_test")
   with self.assertRaises(psycopg.errors.ReadOnlySqlTransaction):
    conn.execute("UPDATE intraday_paper.order_intents SET state='accepted' WHERE session_date=%s",(DAY,))
 def test_read_only_recovery_role_cannot_lock_rows(self):
  with psycopg.connect(DSN) as conn:
   conn.execute("SET LOCAL ROLE intraday_paper_reader_test")
   with self.assertRaises(psycopg.errors.InsufficientPrivilege):
    conn.execute("SELECT client_order_id FROM intraday_paper.order_intents WHERE session_date=%s FOR UPDATE",(DAY,))
if __name__=="__main__":unittest.main()
