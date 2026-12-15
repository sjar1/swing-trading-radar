"""Verify production metadata inventory on disposable PostgreSQL only."""
import os,unittest
from intraday_production_metadata_inventory import inspect,MetadataAuditBlocked
class MetadataInventoryIntegration(unittest.TestCase):
    def test_catalog_constraints_permissions_rls_and_no_writes(self):
        url=os.environ.get("INTRADAY_SCHEMA_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_SCHEMA_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute("CREATE SCHEMA intraday_paper")
            try:
                with setup.cursor() as cur:
                    cur.execute("""CREATE TABLE intraday_paper.sessions (
                        session_date DATE PRIMARY KEY,trading_blocked BOOLEAN NOT NULL)""")
                    cur.execute("""CREATE TABLE intraday_paper.order_intents (
                        client_order_id TEXT PRIMARY KEY,
                        session_date DATE NOT NULL REFERENCES intraday_paper.sessions(session_date),
                        state TEXT NOT NULL CHECK(state IN ('unknown','filled')),
                        broker_order_id TEXT,version BIGINT NOT NULL CHECK(version >= 0))""")
                    cur.execute("ALTER TABLE intraday_paper.order_intents ENABLE ROW LEVEL SECURITY")
                    cur.execute("""CREATE POLICY intent_read ON intraday_paper.order_intents
                        FOR SELECT USING (true)""")
                with psycopg.connect(url) as conn:
                    result=inspect(conn=conn)
                self.assertTrue(result["required_columns_present"])
                self.assertEqual({x["name"] for x in result["tables"]},{"sessions","order_intents"})
                self.assertTrue(any(x["rls_enabled"] for x in result["tables"]))
                self.assertTrue(any(x["name"]=="intent_read" for x in result["rls_policies"]))
                self.assertTrue(any(x["type"]=="f" for x in result["constraints"]))
                self.assertTrue(any(x["primary"] for x in result["indexes"]))
                self.assertFalse(result["production_ack_writes_enabled"])
                self.assertFalse(result["privileges_certified"])
                self.assertEqual(result["database_writes"],0)
                with setup.cursor() as cur:
                    cur.execute("DROP TABLE intraday_paper.order_intents")
                with psycopg.connect(url) as conn:
                    with self.assertRaises(MetadataAuditBlocked):inspect(conn=conn)
            finally:
                with setup.cursor() as cur:cur.execute("DROP SCHEMA intraday_paper CASCADE")
if __name__=="__main__":unittest.main()
