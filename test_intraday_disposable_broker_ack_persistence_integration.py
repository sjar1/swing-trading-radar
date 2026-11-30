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
if __name__=="__main__":unittest.main()
