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
   conn.execute("""
    CREATE TABLE bot2_isolation_test.order_intents (
     account_id text NOT NULL,
     session_date date NOT NULL,
     client_order_id text NOT NULL,
     state text NOT NULL DEFAULT 'reserved',
     PRIMARY KEY (account_id, client_order_id),
     FOREIGN KEY (account_id, session_date)
      REFERENCES bot2_isolation_test.sessions(account_id, session_date)
    );
    CREATE TABLE bot2_isolation_test.order_events (
     account_id text NOT NULL,
     client_order_id text NOT NULL,
     event_id bigint GENERATED ALWAYS AS IDENTITY,
     PRIMARY KEY (account_id, event_id),
     FOREIGN KEY (account_id, client_order_id)
      REFERENCES bot2_isolation_test.order_intents(account_id, client_order_id)
    );
    CREATE TABLE bot2_isolation_test.equity_samples (
     account_id text NOT NULL,
     session_date date NOT NULL,
     equity numeric NOT NULL,
     sample_id bigint GENERATED ALWAYS AS IDENTITY,
     PRIMARY KEY (account_id, sample_id),
     FOREIGN KEY (account_id, session_date)
      REFERENCES bot2_isolation_test.sessions(account_id, session_date)
    );
   """)
   conn.execute("GRANT USAGE ON SCHEMA bot2_isolation_test TO bot2_isolation_test")
   conn.execute("GRANT SELECT ON bot2_isolation_test.account_binding TO bot2_isolation_test")
   conn.execute("GRANT SELECT, INSERT ON bot2_isolation_test.sessions TO bot2_isolation_test")
   conn.execute("""
    GRANT SELECT, INSERT ON bot2_isolation_test.order_intents,
     bot2_isolation_test.order_events, bot2_isolation_test.equity_samples TO bot2_isolation_test;
    GRANT UPDATE (state) ON bot2_isolation_test.order_intents TO bot2_isolation_test;
   """)
   conn.execute("SET LOCAL ROLE bot2_isolation_test")
   self.assertEqual(conn.execute("SELECT account_id FROM bot2_isolation_test.account_binding").fetchone(),
                    ("test-paper-bot2",))
   conn.execute("INSERT INTO bot2_isolation_test.sessions VALUES ('test-paper-bot2', '2026-12-03')")
   with self.assertRaises(psycopg.errors.ForeignKeyViolation), conn.transaction():
    conn.execute("INSERT INTO bot2_isolation_test.sessions VALUES ('test-paper-bot1', '2026-12-03')")
   with self.assertRaises(psycopg.errors.InsufficientPrivilege), conn.transaction():
    conn.execute("UPDATE bot2_isolation_test.account_binding SET account_id = 'test-paper-bot1'")
   inserts = {
    "order_intents": "INSERT INTO bot2_isolation_test.order_intents VALUES (%s, '2026-12-03', 'test-order')",
    "order_events": "INSERT INTO bot2_isolation_test.order_events (account_id, client_order_id) VALUES (%s, 'test-order')",
    "equity_samples": "INSERT INTO bot2_isolation_test.equity_samples (account_id, session_date, equity) VALUES (%s, '2026-12-03', 5000)",
   }
   for table, insert in inserts.items():
    with self.subTest(table=table):
     conn.execute(insert, ("test-paper-bot2",))
     with self.assertRaises(psycopg.errors.ForeignKeyViolation), conn.transaction():
      conn.execute(insert, ("test-paper-bot1",))
   conn.execute("UPDATE bot2_isolation_test.order_intents SET state = 'accepted'")
   self.assertEqual(conn.execute("SELECT state FROM bot2_isolation_test.order_intents").fetchone(),
                    ("accepted",))
   with self.assertRaises(psycopg.errors.InsufficientPrivilege), conn.transaction():
    conn.execute("UPDATE bot2_isolation_test.order_intents SET account_id = 'test-paper-bot1'")
   for table in ("sessions", *inserts):
    for statement in (f"SELECT 1 FROM intraday_paper.{table} LIMIT 0",
                      f"DELETE FROM intraday_paper.{table} WHERE false"):
     with self.subTest(statement=statement):
      with self.assertRaises(psycopg.errors.InsufficientPrivilege), conn.transaction():
       conn.execute(statement)
   conn.rollback()
 @unittest.skipUnless(os.getenv("BOT2_ADAPTER_INTEGRATION") == "YES", "requires pinned pilot checkout")
 def test_account_bound_adapter_with_restricted_login(self):
  from intraday_single_order_db_adapter import DurableAdapterBlocked, DurablePilotAdapter
  from datetime import date, datetime, timezone
  from intraday_session_bootstrap import insert_bot2_session, validate

  from pathlib import Path

  with psycopg.connect(**CONN, autocommit=True) as admin:
   admin.execute("CREATE ROLE anon NOLOGIN; CREATE ROLE authenticated NOLOGIN; CREATE ROLE service_role NOLOGIN")
   admin.execute(Path("sql/bot2_shared_supabase_review.sql").read_text())
   self.assertEqual(admin.execute("""
    SELECT rolcanlogin, rolbypassrls, rolsuper
    FROM pg_roles WHERE rolname = 'bot2_paper_runtime'
   """).fetchone(), (False, False, False))
   admin.execute("""
    INSERT INTO bot2_paper.account_binding (account_id) VALUES ('test-paper-bot2');
    ALTER ROLE bot2_paper_runtime LOGIN PASSWORD 'disposable-test-only';
   """)
   state = validate({"status": "ACTIVE", "equity": "5000", "last_equity": "5000"},
                    [], [], [], datetime(2026, 12, 3, 16, tzinfo=timezone.utc))
   with self.assertRaisesRegex(ValueError, "paper_account_binding_mismatch"):
    insert_bot2_session(admin, state, "test-paper-bot1")
   self.assertTrue(insert_bot2_session(admin, state, "test-paper-bot2"))
   self.assertFalse(insert_bot2_session(admin, {**state, "equity": 6000}, "test-paper-bot2"))
   self.assertEqual(admin.execute(
    "SELECT last_equity, trading_blocked FROM bot2_paper.sessions"
   ).fetchall(), [(5000, True)])
   self.assertEqual(admin.execute("SELECT count(*) FROM bot2_paper.equity_samples").fetchone(), (1,))
   admin.execute("""
    INSERT INTO bot2_paper.order_intents
     (account_id, session_date, client_order_id, symbol, strategy, reserved_risk)
     VALUES ('test-paper-bot2', '2026-12-03', 'intraday-test', 'AAPL', 'vwap_reclaim', 10)
   """)
   with self.assertRaises(psycopg.errors.ForeignKeyViolation):
    admin.execute("""
     INSERT INTO bot2_paper.order_events
      (account_id, client_order_id, broker_status, event_at)
      VALUES ('test-paper-bot1', 'intraday-test', 'accepted', now())
    """)

  def connect_as_bot2():
   return psycopg.connect(**{**CONN, "user": "bot2_paper_runtime",
                             "password": "disposable-test-only"})

  # Simulate the account payload returned by the dedicated PAPER GET.
  account = {"id": "test-paper-bot2"}
  adapter = DurablePilotAdapter(connect_as_bot2, date(2026, 12, 3),
                                fetch_paper_account=lambda: account)
  self.assertEqual(adapter.read_intent("intraday-test"), ("reserved", None))
  account["id"] = "test-paper-bot1"
  with self.assertRaisesRegex(DurableAdapterBlocked, "paper_account_binding_mismatch"):
   adapter.read_intent("intraday-test")
  with self.assertRaises(psycopg.errors.InsufficientPrivilege), connect_as_bot2() as runtime:
   runtime.execute("UPDATE bot2_paper.account_binding SET account_id = 'test-paper-bot1'")
  with self.assertRaises(psycopg.errors.InsufficientPrivilege), connect_as_bot2() as runtime:
   runtime.execute("SELECT 1 FROM intraday_paper.sessions LIMIT 0")
  with self.assertRaises(psycopg.errors.InsufficientPrivilege), connect_as_bot2() as runtime:
   runtime.execute("UPDATE bot2_paper.sessions SET trading_blocked = false")
  with psycopg.connect(**CONN, autocommit=True) as admin:
   admin.execute(Path("sql/bot2_paper_pilot_permissions_review.sql").read_text())

  denied = (
   "UPDATE bot2_paper.order_intents SET state = 'accepted', broker_order_id = 'premature', version = version + 1",
   "UPDATE bot2_paper.order_intents SET reserved_risk = 20",
   "UPDATE bot2_paper.order_intents SET account_id = 'test-paper-bot1'",
   "UPDATE bot2_paper.sessions SET trading_blocked = false",
   "UPDATE bot2_paper.account_binding SET account_id = 'test-paper-bot1'",
   "DELETE FROM bot2_paper.order_intents WHERE false",
   "UPDATE bot2_paper.order_events SET broker_status = 'accepted' WHERE false",
   "INSERT INTO bot2_paper.order_events (account_id, client_order_id, broker_order_id, broker_status, event_at) "
   "VALUES ('test-paper-bot2', 'intraday-test', 'premature', 'accepted', now())",
  )
  for statement in denied:
   with self.subTest(statement=statement):
    with connect_as_bot2() as runtime:
     with self.assertRaises(psycopg.errors.InsufficientPrivilege), runtime.transaction():
      runtime.execute(statement)

  from intraday_single_order_lifecycle import execute_exit_step, execute_one, LifecycleBlocked

  account["id"] = "test-paper-bot2"
  client = "intraday-test"
  broker_order = {"id": "simulated-broker-order", "client_order_id": client,
                  "status": "accepted"}
  writer = DurablePilotAdapter(connect_as_bot2, date(2026, 12, 3),
                               fetch_paper_account=lambda: account,
                               allow_durable_writes=True,
                               fetch_paper_order=lambda order_id: broker_order)
  attempts = []

  def mock_post(endpoint, payload):
   self.assertEqual(endpoint, "/v2/orders")
   self.assertEqual(payload["client_order_id"], client)
   self.assertEqual(adapter.read_intent(client), ("unknown", None))
   attempts.append(client)
   raise TimeoutError("simulated response loss")

  payload = {"client_order_id": client, "symbol": "AAPL", "qty": 1,
             "side": "buy", "type": "limit", "time_in_force": "day",
             "order_class": "bracket", "limit_price": "100.00",
             "take_profit": {"limit_price": "103.00"},
             "stop_loss": {"stop_price": "99.00"}}
  def execute():
   return execute_one(payload=payload, account_isolated=True,
                      flatten_executor_verified=True, session_authorized=True,
                      read_intent=writer.read_intent, mark_unknown=writer.mark_unknown,
                      record_ack=writer.record_ack, post=mock_post)

  with self.assertRaisesRegex(LifecycleBlocked, "submission_ambiguous"):
   execute()
  with self.assertRaisesRegex(LifecycleBlocked, "intent_not_fresh"):
   execute()
  self.assertEqual(attempts, [client])
  ack = {"client_order_id": client, "broker_order_id": broker_order["id"]}
  self.assertTrue(writer.record_ack(client, ack))
  self.assertFalse(writer.record_ack(client, ack))
  self.assertEqual(adapter.read_intent(client), ("accepted", broker_order["id"]))
  with connect_as_bot2() as runtime:
   self.assertEqual(runtime.execute(
    "SELECT broker_status FROM bot2_paper.order_events WHERE client_order_id = %s", (client,)
   ).fetchall(), [("accepted",)])

  with psycopg.connect(**CONN, autocommit=True) as admin:
   admin.execute(Path("sql/bot2_paper_exit_claims_review.sql").read_text())
  action = {"environment": "PAPER", "kind": "cancel_protection", "order_id": "test-stop"}
  self.assertFalse(writer.claim_exit_once(client, action))
  with psycopg.connect(**CONN, autocommit=True) as admin:
   admin.execute(Path("sql/bot2_paper_fill_reconciliation_review.sql").read_text())
  with self.assertRaises(psycopg.errors.InsufficientPrivilege), connect_as_bot2() as runtime:
   runtime.execute("UPDATE bot2_paper.order_intents SET state = 'filled', "
                   "broker_order_id = 'wrong', version = version + 1")
  broker_order.update(status="filled", symbol="AAPL", side="buy",
                      order_class="bracket", filled_qty="1")
  with self.assertRaisesRegex(DurableAdapterBlocked, "broker_entry_fill_unverified"):
   writer.reconcile_filled_entry(client, "wrong")
  self.assertTrue(writer.reconcile_filled_entry(client, broker_order["id"]))
  self.assertFalse(writer.reconcile_filled_entry(client, broker_order["id"]))
  self.assertEqual(adapter.read_intent(client), ("filled", broker_order["id"]))
  observed = []

  def lose_cancel_response(order_id):
   with connect_as_bot2() as runtime:
    self.assertEqual(runtime.execute(
     "SELECT target FROM bot2_paper.pilot_exit_claims"
    ).fetchall(), [(order_id,)])
   observed.append(order_id)
   raise TimeoutError("simulated broker response loss")

  def cancel_once():
   return execute_exit_step(
    approved_action=action,
    read_exit_plan=lambda: {"reason": "protective_cancellation_required",
                            "cancel_order_ids": ["test-stop"]},
    claim_once=lambda approval: writer.claim_exit_once(client, approval),
    cancel_order=lose_cancel_response,
    submit_exit=lambda _: self.fail("unexpected exit order"),
   )

  with self.assertRaisesRegex(LifecycleBlocked, "exit_broker_response_uncertain"):
   cancel_once()
  with self.assertRaisesRegex(LifecycleBlocked, "durable_exit_claim_missing"):
   cancel_once()
  self.assertEqual(observed, ["test-stop"])
  close = {"environment": "PAPER", "kind": "close_position",
           "order": {"client_order_id": "intraday-exit-first"}}
  self.assertTrue(writer.claim_exit_once(client, close))
  close["order"]["client_order_id"] = "intraday-exit-second"
  self.assertFalse(writer.claim_exit_once(client, close))
  with self.assertRaises(psycopg.errors.InsufficientPrivilege), connect_as_bot2() as runtime:
   runtime.execute("DELETE FROM bot2_paper.pilot_exit_claims")

if __name__=="__main__":unittest.main()
