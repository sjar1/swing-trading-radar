"""Opt-in disposable PostgreSQL restart/replay test for exit actions.

Never connect this to Supabase or any shared database. The test provisions
and destroys a dedicated isolated schema and makes no Alpaca calls.
"""
import os
import secrets
import unittest

from intraday_disposable_exit_action_journal import mark_action_unknown,ExitActionBlocked

class RealExitActionJournalIntegration(unittest.TestCase):
    def test_cancel_and_close_restart_replay(self):
        url=os.environ.get("INTRADAY_EXIT_ACTION_TEST_DATABASE_URL")
        if not url:
            self.skipTest("disposable PostgreSQL URL not configured")
        if os.environ.get("INTRADAY_EXIT_ACTION_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable database opt-in not set")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        cancel_id="intraday-cancel-"+secrets.token_hex(6)
        close_id="intraday-close-"+secrets.token_hex(6)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.exit_actions (exit_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.exit_actions VALUES (%s,'cancel_ready',0),(%s,'close_ready',0)").format(sql.Identifier(schema)),(cancel_id,close_id))
                for exit_id,action,expected_state in (
                    (cancel_id,"cancel","cancel_unknown"),
                    (close_id,"close","close_unknown"),
                ):
                    with self.subTest(action=action):
                        with psycopg.connect(url) as first:
                            result=mark_action_unknown(first,schema=schema,exit_id=exit_id,expected_version=0,action=action)
                            self.assertEqual(result["state"],expected_state)
                            self.assertFalse(result["retry_broker_action"])
                        with psycopg.connect(url) as restarted:
                            with self.assertRaisesRegex(ExitActionBlocked,"missing_stale_or_ambiguous_exit"):
                                mark_action_unknown(restarted,schema=schema,exit_id=exit_id,expected_version=0,action=action)
                            restarted.rollback()
                            with restarted.cursor() as cur:
                                cur.execute(sql.SQL("SELECT state,version FROM {}.exit_actions WHERE exit_id=%s").format(sql.Identifier(schema)),(exit_id,))
                                self.assertEqual(cur.fetchone(),(expected_state,1))
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

if __name__=="__main__":
    unittest.main()
