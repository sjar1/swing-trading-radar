"""Disposable-only fill ledger permission, reconciliation and rollback integration tests."""
import os
import unittest
from pathlib import Path
import psycopg
from psycopg import errors

SCHEMA="intraday_paper"
TABLE="intraday_paper.broker_fills_disposable"
class FillLedgerSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES":
            raise RuntimeError("disposable_database_required")
        cls.url=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
        if "@localhost:" not in cls.url:
            raise RuntimeError("localhost_database_required")
        cls.conn=psycopg.connect(cls.url,connect_timeout=5)
        cls.conn.autocommit=True
        with cls.conn.cursor() as c:
            c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
            c.execute("REVOKE ALL ON SCHEMA intraday_paper FROM PUBLIC")
            c.execute("REVOKE ALL ON intraday_paper.broker_fills_disposable FROM PUBLIC")
            for role in ("intraday_fill_writer_test","intraday_fill_reader_test"):
                c.execute("SELECT 1 FROM pg_roles WHERE rolname=%s",(role,))
                if c.fetchone() is None:
                    c.execute(f"CREATE ROLE {role} NOLOGIN")
            c.execute("GRANT USAGE ON SCHEMA intraday_paper TO intraday_fill_writer_test,intraday_fill_reader_test")
            c.execute("GRANT INSERT ON intraday_paper.broker_fills_disposable TO intraday_fill_writer_test")
            c.execute("GRANT SELECT ON intraday_paper.broker_fills_disposable TO intraday_fill_reader_test")
    @classmethod
    def tearDownClass(cls):
        with cls.conn.cursor() as c:
            c.execute("DROP SCHEMA IF EXISTS intraday_paper CASCADE")
            c.execute("DROP ROLE IF EXISTS intraday_fill_writer_test")
            c.execute("DROP ROLE IF EXISTS intraday_fill_reader_test")
        cls.conn.close()
    def setUp(self):
        with self.conn.cursor() as c:
            c.execute(f"TRUNCATE {TABLE}")
    def as_role(self,role,statement,params=None):
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute(f"SET LOCAL ROLE {role}")
                c.execute(statement,params)
                if c.description:
                    return c.fetchall()
    def test_writer_can_insert_but_not_read(self):
        self.as_role("intraday_fill_writer_test",f"""INSERT INTO {TABLE}
            (account_id,fill_id,order_id,symbol,side,quantity,filled_at)
            VALUES ('a','f1','o1','F','buy',2,'2026-12-01T12:00:00Z')""")
        with self.assertRaises(errors.InsufficientPrivilege):
            self.as_role("intraday_fill_writer_test",f"SELECT * FROM {TABLE}")
    def test_reader_can_read_but_not_insert(self):
        self.assertEqual(self.as_role("intraday_fill_reader_test",f"SELECT count(*) FROM {TABLE}"),[(0,)])
        with self.assertRaises(errors.InsufficientPrivilege):
            self.as_role("intraday_fill_reader_test",f"""INSERT INTO {TABLE}
              (account_id,fill_id,order_id,symbol,side,quantity,filled_at)
              VALUES ('a','f1','o1','F','buy',2,'2026-12-01T12:00:00Z')""")
    def test_reader_cannot_delete_or_update(self):
        for query in (f"DELETE FROM {TABLE}",f"UPDATE {TABLE} SET quantity=3"):
            with self.assertRaises(errors.InsufficientPrivilege):
                self.as_role("intraday_fill_reader_test",query)
    def test_read_only_reconciliation_detects_missing_fill(self):
        with self.conn.cursor() as c:
            c.execute(f"""INSERT INTO {TABLE}
            (account_id,fill_id,order_id,symbol,side,quantity,filled_at)
            VALUES ('a','f1','o1','F','buy',2,'2026-12-01T12:00:00Z')""")
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute("SET TRANSACTION READ ONLY")
                c.execute(f"SELECT fill_id FROM {TABLE} WHERE account_id='a'")
                ledger={row[0] for row in c.fetchall()}
                broker={"f1","f2"}
                self.assertEqual(broker-ledger,{"f2"})
                self.assertEqual(ledger-broker,set())
        with self.assertRaises(errors.ReadOnlySqlTransaction):
            with self.conn.transaction():
                with self.conn.cursor() as c:
                    c.execute("SET TRANSACTION READ ONLY")
                    c.execute(f"DELETE FROM {TABLE}")
    def test_schema_repeat_and_rollback_in_transaction(self):
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute(Path("intraday_fill_ledger_disposable.sql").read_text())
                c.execute("CREATE TABLE intraday_paper.rollback_probe (id int)")
                c.execute("SELECT to_regclass('intraday_paper.rollback_probe')")
                self.assertIsNotNone(c.fetchone()[0])
        # Separate savepoint demonstrates rollback of a migration-like DDL operation.
        with self.conn.transaction():
            with self.conn.cursor() as c:
                c.execute("SAVEPOINT ddl_rehearsal")
                c.execute("CREATE TABLE intraday_paper.rollback_probe_two (id int)")
                c.execute("ROLLBACK TO SAVEPOINT ddl_rehearsal")
                c.execute("SELECT to_regclass('intraday_paper.rollback_probe_two')")
                self.assertIsNone(c.fetchone()[0])
if __name__=="__main__":unittest.main()
