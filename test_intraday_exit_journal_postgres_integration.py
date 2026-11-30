"""Opt-in real PostgreSQL restart/replay test. Isolated schema, no Alpaca calls.

Run only against a dedicated disposable PostgreSQL instance. Never point
INTRADAY_EXIT_TEST_DATABASE_URL at a shared/production Supabase database.
"""
import os
import secrets
import unittest

from intraday_exit_journal_adapter import record,ExitJournalBlocked

class RealExitJournalIntegration(unittest.TestCase):
    def test_restart_replay(self):
        url=os.environ.get("INTRADAY_EXIT_TEST_DATABASE_URL")
        if not url:
            self.skipTest("dedicated PostgreSQL integration URL not configured")
        if os.environ.get("INTRADAY_EXIT_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable database opt-in not set")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        exit_id="intraday-integration-"+secrets.token_hex(6)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_recovery (exit_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_recovery_events (exit_id TEXT NOT NULL,version BIGINT NOT NULL,event TEXT NOT NULL,state TEXT NOT NULL,reason TEXT NOT NULL,PRIMARY KEY(exit_id,version))").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.exit_recovery VALUES (%s,%s,%s)").format(sql.Identifier(schema)),(exit_id,"planned",0))
                args=dict(schema=schema,exit_id=exit_id,expected_version=0,
                    event="cancel_requested",open_orders=["o1"],position_qty="1",
                    account_verified=True,snapshot_complete=True,owned_orders_verified=True)
                # Simulate a process restart by using a separate connection.
                with psycopg.connect(url) as first:
                    result=record(first,**args)
                    self.assertEqual(result["state"],"cancel_unknown")
                with psycopg.connect(url) as restarted:
                    with self.assertRaises(ExitJournalBlocked):
                        record(restarted,**args)
                    # A blocked transaction must be rolled back before further reads.
                    restarted.rollback()
                    with restarted.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,version FROM {}.exit_recovery WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                        self.assertEqual(cur.fetchone(),("cancel_unknown",1))
                        cur.execute(sql.SQL("SELECT count(*) FROM {}.exit_recovery_events WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                        self.assertEqual(cur.fetchone()[0],1)
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

if __name__=="__main__":
    unittest.main()
