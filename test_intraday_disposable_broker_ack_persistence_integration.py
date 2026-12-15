"""Real disposable PostgreSQL broker-ack persistence and restart tests."""
import os,secrets,unittest
from intraday_disposable_broker_ack_persistence import persist,AckPersistenceBlocked,PAPER
class DisposableAckPersistenceIntegration(unittest.TestCase):
    def test_atomic_observation_and_restart(self):
        url=os.environ.get("INTRADAY_ACK_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_ACK_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.order_intents (client_order_id TEXT PRIMARY KEY,state TEXT NOT NULL,broker_order_id TEXT,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                for outcome in ("new","filled","timeout","mismatch"):
                    with self.subTest(outcome=outcome):
                        client="intraday-"+outcome+"-"+secrets.token_hex(5)
                        with setup.cursor() as cur:
                            cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,))
                        calls=[]
                        def get(path):
                            calls.append(path)
                            if outcome=="timeout":raise TimeoutError("injected timeout")
                            return {"id":"broker-"+outcome,"client_order_id":("intraday-wrong" if outcome=="mismatch" else client),"status":("filled" if outcome=="filled" else "new")}
                        def invoke():
                            with psycopg.connect(url) as conn:
                                return persist(conn,schema=schema,client_order_id=client,
                                    broker_base=PAPER,account_verified=True,get=get)
                        if outcome in ("timeout","mismatch"):
                            with self.assertRaises(AckPersistenceBlocked):invoke()
                        else:
                            r=invoke()
                            self.assertEqual(r["database_writes"],1)
                            self.assertFalse(r["retry_submission"])
                            self.assertFalse(r["position_flat_verified"])
                        with psycopg.connect(url) as conn:
                            with conn.cursor() as cur:
                                cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                                row=cur.fetchone()
                        if outcome in ("timeout","mismatch"):
                            self.assertEqual(row,("unknown",None,0))
                        else:
                            self.assertEqual(row,(("filled" if outcome=="filled" else "accepted"),"broker-"+outcome,1))
                            with self.assertRaises(AckPersistenceBlocked):invoke()
                            self.assertEqual(len(calls),1,"replay must not call broker")
                with psycopg.connect(url) as conn:
                    with self.assertRaises(AckPersistenceBlocked):
                        persist(conn,schema="intraday_paper",client_order_id="intraday-x",
                            broker_base=PAPER,account_verified=True,get=lambda _:None)
            finally:
                with setup.cursor() as cur:cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
    def test_transaction_rollback_on_database_trigger_failure(self):
        url=os.environ.get("INTRADAY_ACK_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_ACK_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        client="intraday-trigger-"+secrets.token_hex(5)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.order_intents (client_order_id TEXT PRIMARY KEY,state TEXT NOT NULL,broker_order_id TEXT,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,))
                    cur.execute(sql.SQL("""CREATE FUNCTION {}.reject_ack() RETURNS trigger LANGUAGE plpgsql AS $body$
                        BEGIN RAISE EXCEPTION 'injected durable write failure'; END $body$""").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("""CREATE TRIGGER reject_ack BEFORE UPDATE ON {}.order_intents
                        FOR EACH ROW EXECUTE FUNCTION {}.reject_ack()""").format(sql.Identifier(schema),sql.Identifier(schema)))
                calls=[]
                def get(path):
                    calls.append(path)
                    return {"id":"broker-trigger","client_order_id":client,"status":"filled"}
                def invoke():
                    with psycopg.connect(url) as conn:
                        return persist(conn,schema=schema,client_order_id=client,
                            broker_base=PAPER,account_verified=True,get=get)
                with self.assertRaisesRegex(AckPersistenceBlocked,"transaction_failed_no_retry"):
                    invoke()
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("unknown",None,0))
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP TRIGGER reject_ack ON {}.order_intents").format(sql.Identifier(schema)))
                result=invoke()
                self.assertEqual((result["durable_state"],result["version"]),("filled",1))
                with self.assertRaises(AckPersistenceBlocked):invoke()
                self.assertEqual(len(calls),2,"replay must never re-query broker")
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
