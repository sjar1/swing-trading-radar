"""Disposable PostgreSQL-only heartbeat ledger integration test."""
import os
import unittest
from pathlib import Path

class HeartbeatLedgerTest(unittest.TestCase):
    def test_disposable_ledger_constraints(self):
        self.assertEqual(os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE"), "YES")
        url = os.environ.get("INTRADAY_HEARTBEAT_TEST_DATABASE_URL", "")
        self.assertTrue(url.startswith("postgresql://"))
        self.assertIn("@localhost:", url)
        import psycopg
        from psycopg import errors
        with psycopg.connect(url, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(Path("intraday_heartbeat_ledger_disposable.sql").read_text())
                conn.commit()
                cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                    (source,healthy,unmatched_fills,unattributed_positions)
                    VALUES ('independent_reconciliation',false,0,0)""")
                conn.commit()
                cur.execute("""SELECT healthy,account_history_complete,position_attribution_certified
                    FROM intraday_paper.reconciliation_heartbeats ORDER BY id DESC LIMIT 1""")
                self.assertEqual(cur.fetchone(), (False, False, False))
                with self.assertRaises(errors.CheckViolation):
                    cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                        (source,healthy,unmatched_fills,unattributed_positions)
                        VALUES ('independent_reconciliation',true,0,0)""")
                conn.rollback()
                cur.execute("SELECT COUNT(*) FROM intraday_paper.reconciliation_heartbeats")
                self.assertEqual(cur.fetchone()[0], 1)

if __name__ == "__main__": unittest.main()
