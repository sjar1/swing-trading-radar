"""Opt-in restart/replay integration test on disposable PostgreSQL only.

Never use Supabase or any shared database. This test creates and drops an
isolated schema and never connects to Alpaca.
"""
import os
import secrets
import unittest
from intraday_disposable_attempt_journal import mark_unknown,AttemptJournalBlocked

class RealAttemptJournalIntegration(unittest.TestCase):
    def test_restart_and_replay(self):
        url=os.environ.get("INTRADAY_ATTEMPT_TEST_DATABASE_URL")
        if not url:
            self.skipTest("disposable PostgreSQL URL not configured")
        if os.environ.get("INTRADAY_ATTEMPT_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable database opt-in not set")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        client_id="intraday-integration-"+secrets.token_hex(6)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.pilot_attempts (client_order_id TEXT PRIMARY KEY,state TEXT NOT NULL,version BIGINT NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.pilot_attempts VALUES (%s,'reserved',0)").format(sql.Identifier(schema)),(client_id,))
                with psycopg.connect(url) as first:
                    self.assertTrue(mark_unknown(first,schema=schema,client_order_id=client_id))
                with psycopg.connect(url) as restarted:
                    with self.assertRaisesRegex(AttemptJournalBlocked,"missing_stale_or_ambiguous_attempt"):
                        mark_unknown(restarted,schema=schema,client_order_id=client_id)
                    restarted.rollback()
                    with restarted.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,version FROM {}.pilot_attempts WHERE client_order_id=%s").format(sql.Identifier(schema)),(client_id,))
                        self.assertEqual(cur.fetchone(),("unknown",1))
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

if __name__=="__main__":
    unittest.main()
