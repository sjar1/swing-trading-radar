"""Disposable PostgreSQL cancel -> broker observation -> close rehearsal.

Injected broker transports only. Never contacts Alpaca or production database.
Cancellation acknowledgment does not prove terminality; closing acknowledgment
does not prove fill or flatness.
"""
import os,secrets,unittest
from intraday_disposable_exit_action_journal import mark_action_unknown,ExitActionBlocked
from intraday_disposable_cancel_transport import cancel_once,CancelTransportBlocked,PAPER
from intraday_disposable_close_transport import close_once,CloseTransportBlocked
from intraday_disposable_exit_state_reader import read

class ProtectiveExitTransportRehearsal(unittest.TestCase):
    def test_cancel_then_close_with_restart_and_fail_closed_replay(self):
        url=os.environ.get("INTRADAY_EXIT_REHEARSAL_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_EXIT_REHEARSAL_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        cancel_id="intraday-cancel-"+secrets.token_hex(5)
        close_id="intraday-close-"+secrets.token_hex(5)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_actions (exit_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    for eid,state in ((cancel_id,"cancel_ready"),(close_id,"close_ready")):
                        cur.execute(sql.SQL("INSERT INTO {}.exit_actions VALUES (%s,%s,0)").format(sql.Identifier(schema)),(eid,state))
                calls=[]
                def durable(action):
                    def save(s,e,*_):
                        with psycopg.connect(url) as conn:
                            r=mark_action_unknown(conn,schema=s,exit_id=e,expected_version=0,action=action)
                        return r["state"]==action+"_unknown"
                    return save
                def delete(path):
                    calls.append(("DELETE",path))
                    return 204
                cancel_kwargs=dict(schema=schema,exit_id=cancel_id,order_id="owned-protection-1",
                    client_order_id="intraday-protection-1",broker_base=PAPER,
                    account_verified=True,exclusive_account_verified=True,order_ownership_verified=True,
                    mark_cancel_unknown=durable("cancel"),delete=delete)
                c=cancel_once(**cancel_kwargs)
                self.assertFalse(c["cancel_confirmed"])
                self.assertFalse(c["flat_verified"])
                with psycopg.connect(url) as conn:
                    self.assertEqual(read(conn,schema=schema,exit_id=cancel_id),("cancel_unknown",1))
                # A 204 alone MUST NOT permit closing: require independent
                # terminal-order evidence, represented by an injected boolean.
                close_kwargs=dict(schema=schema,exit_id=close_id,client_order_id="intraday-close-1",
                    symbol="AAPL",position_qty="1",broker_base=PAPER,account_verified=True,
                    exclusive_account_verified=True,position_ownership_verified=True,
                    protective_orders_terminal_verified=False,open_order_ids=[],
                    mark_close_unknown=durable("close"),
                    post=lambda path,payload:(calls.append(("POST",path)) or
                        {"id":"broker-close-1","client_order_id":payload["client_order_id"]}))
                with self.assertRaises(CloseTransportBlocked):close_once(**close_kwargs)
                self.assertEqual(len(calls),1)
                with psycopg.connect(url) as conn:
                    self.assertEqual(read(conn,schema=schema,exit_id=close_id),("close_ready",0))
                # Simulate separate verified terminal-order observation.
                close_kwargs["protective_orders_terminal_verified"]=True
                result=close_once(**close_kwargs)
                self.assertEqual(result["status"],"CLOSE_ACKNOWLEDGED_NOT_FILLED")
                self.assertFalse(result["flat_verified"])
                self.assertFalse(result["retry_close"])
                self.assertEqual(len(calls),2)
                with psycopg.connect(url) as conn:
                    self.assertEqual(read(conn,schema=schema,exit_id=close_id),("close_unknown",1))
                with self.assertRaises(CancelTransportBlocked):cancel_once(**cancel_kwargs)
                with self.assertRaises(CloseTransportBlocked):close_once(**close_kwargs)
                self.assertEqual(len(calls),2,"restart/replay must not send broker commands")
                with psycopg.connect(url) as conn:
                    self.assertEqual(read(conn,schema=schema,exit_id=cancel_id),("cancel_unknown",1))
                    self.assertEqual(read(conn,schema=schema,exit_id=close_id),("close_unknown",1))
            finally:
                with setup.cursor() as cur:cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
