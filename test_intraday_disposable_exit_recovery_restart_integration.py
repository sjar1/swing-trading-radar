"""Actual disposable PostgreSQL restart + injected read-only PAPER recovery test.

No Alpaca credentials, broker network, or production database access.
"""
import os,secrets,unittest
from intraday_disposable_exit_action_journal import mark_action_unknown
from intraday_disposable_exit_state_reader import read,ExitStateReadBlocked
from intraday_durable_exit_read_only_review import inspect,DurableExitReviewBlocked,PAPER
class ExitRecoveryRestartIntegration(unittest.TestCase):
    def test_durable_exit_recovery_after_restart(self):
        url=os.environ.get("INTRADAY_EXIT_RECOVERY_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_EXIT_RECOVERY_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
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
                            cur.execute(sql.SQL("INSERT INTO {}.exit_actions VALUES (%s,%s,0)").format(sql.Identifier(schema)),(exit_id,action+"_ready"))
                        with psycopg.connect(url) as conn:
                            result=mark_action_unknown(conn,schema=schema,exit_id=exit_id,expected_version=0,action=action)
                        self.assertEqual(result["state"],action+"_unknown")
                        # New connections model a process restart. The actual
                        # broker-facing GET is injected, never a live HTTP call.
                        calls=[]
                        def read_exit(e):
                            with psycopg.connect(url) as conn:
                                return read(conn,schema=schema,exit_id=e)
                        def get(path):
                            calls.append(path)
                            if path=="/v2/orders/broker-exit-1":
                                return {"id":"broker-exit-1","client_order_id":"intraday-exit-child",
                                        "symbol":"AAPL","order_class":"simple",
                                        "status":"canceled","qty":"1","filled_qty":"0"}
                            if path=="/v2/orders?status=open&limit=500&nested=true":return []
                            if path=="/v2/positions":
                                return [{"symbol":"AAPL","qty":"1","side":"long"}]
                            raise AssertionError(path)
                        kw=dict(read_exit=read_exit,get=get,broker_base=PAPER,
                                account_verified=True,exit_id=exit_id,expected_symbol="AAPL",
                                attributed_qty="1",owned_order_ids=["broker-exit-1"],
                                expected_client_order_ids={"broker-exit-1":"intraday-exit-child"})
                        evidence=inspect(**kw)
                        self.assertEqual(evidence["durable_state"],action+"_unknown")
                        self.assertEqual(evidence["durable_version"],1)
                        self.assertFalse(evidence["position_flat_verified"])
                        self.assertFalse(evidence["retry_cancel"])
                        self.assertFalse(evidence["retry_close"])
                        self.assertFalse(evidence["execution_enabled"])
                        self.assertEqual((evidence["broker_writes"],evidence["database_writes"]),(0,0))
                        self.assertEqual(len(calls),3)
                        with self.assertRaises(DurableExitReviewBlocked):
                            inspect(**{**kw,"get":lambda _: (_ for _ in ()).throw(TimeoutError())})
                        with psycopg.connect(url) as conn:
                            self.assertEqual(read(conn,schema=schema,exit_id=exit_id),(action+"_unknown",1))
                with psycopg.connect(url) as conn:
                    with self.assertRaises(ExitStateReadBlocked):
                        read(conn,schema="intraday_paper",exit_id="intraday-any")
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
