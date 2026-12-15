"""Disposable end-to-end order acknowledgment -> exit recovery integration.

Uses actual disposable PostgreSQL and injected read-only PAPER responses.
No production schema, broker credentials, HTTP POST/DELETE or trading workflow.
"""
import os,secrets,unittest
from intraday_disposable_broker_ack_persistence import persist,AckPersistenceBlocked,PAPER
from intraday_disposable_exit_action_journal import mark_action_unknown,ExitActionBlocked
from intraday_disposable_exit_state_reader import read
from intraday_durable_exit_read_only_review import inspect,DurableExitReviewBlocked

class DisposableOrderExitLifecycleIntegration(unittest.TestCase):
    def test_ack_to_protective_exit_restart_and_replay(self):
        url=os.environ.get("INTRADAY_LIFECYCLE_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_LIFECYCLE_TEST_DISPOSABLE")!="YES":
            self.skipTest("dedicated disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        client="intraday-parent-"+secrets.token_hex(5)
        exit_id="intraday-exit-"+secrets.token_hex(5)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.order_intents (client_order_id TEXT PRIMARY KEY,state TEXT NOT NULL,broker_order_id TEXT,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_actions (exit_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,))
                    cur.execute(sql.SQL("INSERT INTO {}.exit_actions VALUES (%s,'cancel_ready',0)").format(sql.Identifier(schema)),(exit_id,))
                calls=[]
                def broker_get(path):
                    calls.append(path)
                    if path.startswith("/v2/orders:by_client_order_id?"):
                        return {"id":"parent-broker-1","client_order_id":client,"status":"filled"}
                    if path=="/v2/orders/exit-broker-1":
                        return {"id":"exit-broker-1","client_order_id":"intraday-protective-child",
                                "symbol":"AAPL","order_class":"simple","status":"canceled",
                                "qty":"1","filled_qty":"0"}
                    if path=="/v2/orders?status=open&limit=500&nested=true":return []
                    if path=="/v2/positions":return [{"symbol":"AAPL","qty":"1","side":"long"}]
                    raise AssertionError("unexpected broker GET")
                with psycopg.connect(url) as conn:
                    ack=persist(conn,schema=schema,client_order_id=client,broker_base=PAPER,
                                account_verified=True,get=broker_get)
                self.assertEqual(ack["durable_state"],"filled")
                self.assertFalse(ack["position_flat_verified"])
                with psycopg.connect(url) as conn:
                    journal=mark_action_unknown(conn,schema=schema,exit_id=exit_id,
                                                expected_version=0,action="cancel")
                self.assertEqual(journal["state"],"cancel_unknown")
                # Process restart: all observations now use fresh connections.
                def read_exit(e):
                    with psycopg.connect(url) as conn:return read(conn,schema=schema,exit_id=e)
                kwargs=dict(read_exit=read_exit,get=broker_get,broker_base=PAPER,
                            account_verified=True,exit_id=exit_id,expected_symbol="AAPL",
                            attributed_qty="1",owned_order_ids=["exit-broker-1"],
                            expected_client_order_ids={"exit-broker-1":"intraday-protective-child"})
                review=inspect(**kwargs)
                self.assertEqual(review["durable_state"],"cancel_unknown")
                self.assertTrue(review["terminal_orders_verified"])
                self.assertFalse(review["position_flat_verified"])
                self.assertFalse(review["retry_cancel"])
                self.assertFalse(review["retry_close"])
                self.assertFalse(review["execution_enabled"])
                self.assertEqual((review["broker_writes"],review["database_writes"]),(0,0))
                before=len(calls)
                with psycopg.connect(url) as conn:
                    with self.assertRaises(AckPersistenceBlocked):
                        persist(conn,schema=schema,client_order_id=client,broker_base=PAPER,
                                account_verified=True,get=broker_get)
                    with self.assertRaises(ExitActionBlocked):
                        mark_action_unknown(conn,schema=schema,exit_id=exit_id,
                                            expected_version=0,action="cancel")
                self.assertEqual(len(calls),before,"durable replay must not reach broker")
                with self.assertRaises(DurableExitReviewBlocked):
                    inspect(**{**kwargs,"get":lambda _: (_ for _ in ()).throw(TimeoutError())})
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("filled","parent-broker-1",1))
                        cur.execute(sql.SQL("SELECT state,version FROM {}.exit_actions WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                        self.assertEqual(cur.fetchone(),("cancel_unknown",1))
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
