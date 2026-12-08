"""Disposable PostgreSQL + injected broker transport integration.

No Alpaca credentials, HTTP clients, production schemas, or shared databases.
A durable unknown state must survive restart and block any duplicate action.
"""
import os
import secrets
import unittest
from intraday_disposable_exit_action_journal import mark_action_unknown
from intraday_disposable_cancel_transport import cancel_once,CancelTransportBlocked
from intraday_disposable_close_transport import close_once,CloseTransportBlocked

class DisposableExitTransportIntegration(unittest.TestCase):
    def test_durable_cancel_and_close_restart_replay(self):
        url=os.environ.get("INTRADAY_EXIT_ACTION_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_EXIT_ACTION_TEST_DISPOSABLE")!="YES":
            self.skipTest("dedicated disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_actions (exit_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                for action in ("cancel","close"):
                    with self.subTest(action=action):
                        exit_id="intraday-"+action+"-"+secrets.token_hex(6)
                        with setup.cursor() as cur:
                            cur.execute(sql.SQL("INSERT INTO {}.exit_actions VALUES (%s,%s,0)").format(sql.Identifier(schema)),
                                        (exit_id,action+"_ready"))
                        calls=[]
                        def durable(s,e,*_):
                            with psycopg.connect(url) as conn:
                                result=mark_action_unknown(conn,schema=s,exit_id=e,expected_version=0,action=action)
                            return result["state"]==action+"_unknown"
                        def delete(path):
                            calls.append(("delete",path))
                            raise TimeoutError("simulated uncertain cancellation")
                        def post(path,payload):
                            calls.append(("post",path))
                            raise TimeoutError("simulated uncertain closing order")
                        def invoke():
                            if action=="cancel":
                                return cancel_once(schema=schema,exit_id=exit_id,
                                    order_id="broker-owned-1",client_order_id="intraday-owned-1",
                                    broker_base="https://paper-api.alpaca.markets",
                                    account_verified=True,exclusive_account_verified=True,
                                    order_ownership_verified=True,
                                    mark_cancel_unknown=durable,delete=delete)
                            return close_once(schema=schema,exit_id=exit_id,
                                client_order_id="intraday-close-1",symbol="AAPL",position_qty="1",
                                broker_base="https://paper-api.alpaca.markets",
                                account_verified=True,exclusive_account_verified=True,
                                position_ownership_verified=True,protective_orders_terminal_verified=True,
                                open_order_ids=[],mark_close_unknown=durable,post=post)
                        with self.assertRaisesRegex((CancelTransportBlocked if action=="cancel" else CloseTransportBlocked),"never_retry"):
                            invoke()
                        self.assertEqual(len(calls),1)
                        # Reopen DB connection in durable() to model process restart.
                        with self.assertRaisesRegex((CancelTransportBlocked if action=="cancel" else CloseTransportBlocked),"durable_"):
                            invoke()
                        self.assertEqual(len(calls),1,"replay must never reach injected broker")
                        with psycopg.connect(url) as check:
                            with check.cursor() as cur:
                                cur.execute(sql.SQL("SELECT state,version FROM {}.exit_actions WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                                self.assertEqual(cur.fetchone(),(action+"_unknown",1))
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

if __name__=="__main__":
    unittest.main()
