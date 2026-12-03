"""Review-only migration tests on disposable clone; no Supabase or Alpaca."""
import os,unittest
import psycopg
CONN=dict(host="localhost",port=5432,dbname="postgres",user="postgres",password="postgres")
def query_as_runtime(sql,params=None):
 with psycopg.connect(**CONN) as conn:
  with conn.cursor() as cur:
   cur.execute("SET ROLE intraday_paper_runtime")
   cur.execute(sql,params)
   if cur.description:return cur.fetchall()
class MigrationTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  if os.getenv("INTRADAY_MIGRATION_DISPOSABLE")!="YES" or os.getenv("INTRADAY_PAPER_ORDERS")!="0":
   raise RuntimeError("BLOCKED: disposable test only")
 def test_role_and_grants(self):
  with psycopg.connect(**CONN) as conn:
   with conn.cursor() as c:
    c.execute("SELECT rolsuper,rolbypassrls,rolcreatedb,rolcreaterole FROM pg_roles WHERE rolname='intraday_paper_runtime'")
    self.assertEqual(c.fetchone(),(False,False,False,False))
    for t in ("sessions","order_intents","order_events","equity_samples"):
     c.execute("SELECT relrowsecurity FROM pg_class WHERE oid=%s::regclass",(f"intraday_paper.{t}",))
     self.assertTrue(c.fetchone()[0])
     c.execute("SELECT count(*) FROM pg_policies WHERE schemaname='intraday_paper' AND tablename=%s AND policyname='second_paper_runtime'",(t,))
     self.assertEqual(c.fetchone()[0],1)
     c.execute("SELECT has_table_privilege('intraday_paper_runtime',%s,'DELETE')",(f"intraday_paper.{t}",))
     self.assertFalse(c.fetchone()[0])
    c.execute("SELECT has_schema_privilege('intraday_paper_runtime','intraday_paper','CREATE')")
    self.assertFalse(c.fetchone()[0])
 def test_runtime_inserts_and_foreign_keys(self):
  query_as_runtime("""INSERT INTO intraday_paper.sessions
   (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision)
   VALUES ('2026-12-01',5000,5000,5000,0,false,0)""")
  query_as_runtime("""INSERT INTO intraday_paper.order_intents
   (client_order_id,session_date,symbol,strategy,reserved_risk)
   VALUES ('intraday-test-1','2026-12-01','TEST','vwap_reclaim',10)""")
  query_as_runtime("""INSERT INTO intraday_paper.order_events
   (client_order_id,broker_status,event_at) VALUES ('intraday-test-1','accepted',now())""")
  query_as_runtime("""INSERT INTO intraday_paper.equity_samples
   (session_date,sampled_at,equity) VALUES ('2026-12-01',now(),5000)""")
  self.assertEqual(query_as_runtime("SELECT count(*) FROM intraday_paper.order_events"),[(1,)])
  query_as_runtime("""INSERT INTO intraday_paper.order_events
   (client_order_id,broker_status,event_at) VALUES ('intraday-test-1','filled',now())""")
  query_as_runtime("""INSERT INTO intraday_paper.equity_samples
   (session_date,sampled_at,equity) VALUES ('2026-12-01',now()+interval '1 second',5001)""")
  self.assertEqual(query_as_runtime("SELECT count(*) FROM intraday_paper.order_events"),[(2,)])
  with self.assertRaises(psycopg.Error):
   query_as_runtime("""INSERT INTO intraday_paper.order_events
     (client_order_id,broker_status,event_at) VALUES ('intraday-missing','new',now())""")
 def test_reject_forbidden_operations(self):
  for sql in ("DELETE FROM intraday_paper.order_intents WHERE false",
              "UPDATE intraday_paper.order_events SET broker_status='new' WHERE false",
              "ALTER TABLE intraday_paper.sessions DISABLE ROW LEVEL SECURITY",
              "CREATE TABLE intraday_paper.unauthorized (id int)"):
   with self.subTest(sql=sql),self.assertRaises(psycopg.Error):
    query_as_runtime(sql)
 def test_runtime_can_update_intent(self):
  # Give this test its own row so it does not depend on unittest alphabetical ordering.
  query_as_runtime("""INSERT INTO intraday_paper.sessions
   (session_date,prior_close_equity,peak_equity,last_equity,drawdown,trading_blocked,revision)
   VALUES ('2026-12-02',5000,5000,5000,0,false,0)""")
  query_as_runtime("""INSERT INTO intraday_paper.order_intents
   (client_order_id,session_date,symbol,strategy,reserved_risk)
   VALUES ('intraday-test-update','2026-12-02','TEST','vwap_reclaim',10)""")
  query_as_runtime("UPDATE intraday_paper.order_intents SET state='accepted',version=1 WHERE client_order_id='intraday-test-update'")
  self.assertEqual(query_as_runtime("SELECT state,version FROM intraday_paper.order_intents WHERE client_order_id='intraday-test-update'"),[('accepted',1)])
 def test_shared_database_account_binding_prototype(self):
  # Model a separate Bot 2 schema alongside an existing ledger in the same database.
  with psycopg.connect(**CONN) as conn:
   conn.execute("CREATE ROLE bot2_isolation_test NOLOGIN NOSUPERUSER NOBYPASSRLS NOINHERIT")
   conn.execute("CREATE SCHEMA bot2_isolation_test")
   conn.execute("""
    CREATE TABLE bot2_isolation_test.account_binding (
     singleton boolean PRIMARY KEY CHECK (singleton),
     account_id text NOT NULL UNIQUE
    )
   """)
   conn.execute("INSERT INTO bot2_isolation_test.account_binding VALUES (true, 'test-paper-bot2')")
   conn.execute("""
    CREATE TABLE bot2_isolation_test.sessions (
     account_id text REFERENCES bot2_isolation_test.account_binding(account_id),
     session_date date,
     PRIMARY KEY (account_id, session_date)
    )
   """)
   conn.execute("GRANT USAGE ON SCHEMA bot2_isolation_test TO bot2_isolation_test")
   conn.execute("GRANT SELECT ON bot2_isolation_test.account_binding TO bot2_isolation_test")
   conn.execute("GRANT SELECT, INSERT ON bot2_isolation_test.sessions TO bot2_isolation_test")
   conn.execute("SET LOCAL ROLE bot2_isolation_test")
   self.assertEqual(conn.execute("SELECT account_id FROM bot2_isolation_test.account_binding").fetchone(),
                    ("test-paper-bot2",))
   conn.execute("INSERT INTO bot2_isolation_test.sessions VALUES ('test-paper-bot2', '2026-12-03')")
   with self.assertRaises(psycopg.errors.ForeignKeyViolation), conn.transaction():
    conn.execute("INSERT INTO bot2_isolation_test.sessions VALUES ('test-paper-bot1', '2026-12-03')")
   with self.assertRaises(psycopg.errors.InsufficientPrivilege), conn.transaction():
    conn.execute("UPDATE bot2_isolation_test.account_binding SET account_id = 'test-paper-bot1'")
   with self.assertRaises(psycopg.errors.InsufficientPrivilege), conn.transaction():
    conn.execute("SELECT 1 FROM intraday_paper.sessions LIMIT 0")
   conn.rollback()
if __name__=="__main__":unittest.main()
