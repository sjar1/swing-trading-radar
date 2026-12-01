"""Verify reader/writer separation in disposable PostgreSQL only."""
import os
import unittest
from pathlib import Path
import psycopg
from psycopg import errors

class HeartbeatPermissionsRehearsal(unittest.TestCase):
    def test_least_privilege_and_rls(self):
        self.assertEqual(os.environ.get("INTRADAY_HEARTBEAT_TEST_DISPOSABLE"),"YES")
        url=os.environ["INTRADAY_HEARTBEAT_TEST_DATABASE_URL"]
        self.assertIn("@localhost:",url)
        with psycopg.connect(url,connect_timeout=5) as conn:
            with conn.cursor() as cur:
                cur.execute(Path("intraday_heartbeat_ledger_disposable.sql").read_text())
                cur.execute(Path("intraday_heartbeat_security_disposable.sql").read_text())
            conn.commit()
            with conn.cursor() as cur:
                cur.execute("""SELECT relrowsecurity,relforcerowsecurity FROM pg_class
                    WHERE oid='intraday_paper.reconciliation_heartbeats'::regclass""")
                self.assertEqual(cur.fetchone(),(True,True))
                for role,priv,expected in (
                    ("intraday_heartbeat_reader","SELECT",True),
                    ("intraday_heartbeat_reader","INSERT",False),
                    ("intraday_heartbeat_reader","UPDATE",False),
                    ("intraday_heartbeat_reader","DELETE",False),
                    ("intraday_heartbeat_writer","INSERT",True),
                    ("intraday_heartbeat_writer","SELECT",False),
                    ("intraday_heartbeat_writer","UPDATE",False),
                    ("intraday_heartbeat_writer","DELETE",False)):
                    cur.execute("SELECT has_table_privilege(%s,'intraday_paper.reconciliation_heartbeats',%s)",(role,priv))
                    self.assertIs(cur.fetchone()[0],expected,(role,priv))
                cur.execute("SET ROLE intraday_heartbeat_writer")
                cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                    (source,healthy,unmatched_fills,unattributed_positions)
                    VALUES ('independent_reconciliation',false,0,0)""")
                cur.execute("RESET ROLE")
            conn.commit()
            with conn.cursor() as cur:
                cur.execute("SET ROLE intraday_heartbeat_reader")
                cur.execute("SELECT count(*) FROM intraday_paper.reconciliation_heartbeats")
                self.assertEqual(cur.fetchone()[0],1)
                cur.execute("RESET ROLE")
            conn.commit()
            with self.assertRaises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute("SET ROLE intraday_heartbeat_reader")
                    cur.execute("""INSERT INTO intraday_paper.reconciliation_heartbeats
                        (source,healthy,unmatched_fills,unattributed_positions)
                        VALUES ('independent_reconciliation',false,0,0)""")
            conn.rollback()
            with self.assertRaises(errors.InsufficientPrivilege):
                with conn.cursor() as cur:
                    cur.execute("SET ROLE intraday_heartbeat_writer")
                    cur.execute("SELECT count(*) FROM intraday_paper.reconciliation_heartbeats")
            conn.rollback()

if __name__=="__main__":unittest.main()
