"""Rehearse idempotent heartbeat migration and rollback on disposable PostgreSQL."""
import os
import unittest
from pathlib import Path

class MigrationRehearsal(unittest.TestCase):
    def test_create_repeat_and_rollback(self):
        self.assertEqual(os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE"),"YES")
        url=os.environ.get("INTRADAY_HEARTBEAT_TEST_DATABASE_URL","")
        self.assertTrue(url.startswith("postgresql://"))
        self.assertIn("@localhost:",url)
        import psycopg
        migration=Path("intraday_heartbeat_ledger_disposable.sql").read_text()
        with psycopg.connect(url,connect_timeout=5) as conn:
            with conn.cursor() as cur:
                # Simulate existing production schema and unrelated data.
                cur.execute("CREATE SCHEMA IF NOT EXISTS intraday_paper")
                cur.execute("CREATE TABLE IF NOT EXISTS intraday_paper.migration_rehearsal_sentinel (id int primary key)")
                cur.execute("INSERT INTO intraday_paper.migration_rehearsal_sentinel VALUES (42) ON CONFLICT DO NOTHING")
                cur.execute(migration)
                cur.execute(migration)
                cur.execute("""SELECT COUNT(*) FROM information_schema.tables
                    WHERE table_schema='intraday_paper' AND table_name='reconciliation_heartbeats'""")
                self.assertEqual(cur.fetchone()[0],1)
                cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                    (source,healthy,unmatched_fills,unattributed_positions)
                    VALUES ('independent_reconciliation',false,0,0)""")
                cur.execute("SELECT COUNT(*) FROM intraday_paper.reconciliation_heartbeats")
                self.assertEqual(cur.fetchone()[0],1)
                # Rollback drops only new table, never the shared schema.
                cur.execute("DROP TABLE intraday_paper.reconciliation_heartbeats")
                cur.execute("""SELECT COUNT(*) FROM intraday_paper.migration_rehearsal_sentinel WHERE id=42""")
                self.assertEqual(cur.fetchone()[0],1)
                cur.execute("""SELECT to_regclass('intraday_paper.reconciliation_heartbeats')""")
                self.assertIsNone(cur.fetchone()[0])
                cur.execute("""SELECT to_regclass('intraday_paper.migration_rehearsal_sentinel')""")
                self.assertIsNotNone(cur.fetchone()[0])
            conn.commit()

if __name__=="__main__": unittest.main()
