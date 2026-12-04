"""Real isolated PostgreSQL rehearsal of production-shaped acknowledgment schema.

Uses an ephemeral GitHub Actions PostgreSQL service, never production credentials.
The name intraday_paper exists ONLY inside that disposable service.
"""
import os,unittest
from intraday_production_ack_schema_audit import audit
from intraday_single_order_db_adapter import DurablePilotAdapter,DurableAdapterBlocked
from datetime import date
class ProductionShapeIntegration(unittest.TestCase):
    def test_schema_and_blocked_session(self):
        url=os.environ.get("INTRADAY_SCHEMA_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_SCHEMA_TEST_DISPOSABLE")!="YES":
            self.skipTest("isolated PostgreSQL service not configured")
        import psycopg
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute("CREATE SCHEMA intraday_paper")
                cur.execute("""CREATE TABLE intraday_paper.sessions (
                    session_date DATE PRIMARY KEY, trading_blocked BOOLEAN NOT NULL)""")
                cur.execute("""CREATE TABLE intraday_paper.order_intents (
                    client_order_id TEXT PRIMARY KEY, session_date DATE NOT NULL
                    REFERENCES intraday_paper.sessions(session_date),
                    state TEXT NOT NULL, broker_order_id TEXT, version BIGINT NOT NULL)""")
                cur.execute("INSERT INTO intraday_paper.sessions VALUES (%s,TRUE)",(date(2026,11,30),))
                cur.execute("""INSERT INTO intraday_paper.order_intents
                    VALUES ('intraday-disposable',%s,'unknown',NULL,0)""",(date(2026,11,30),))
            try:
                with psycopg.connect(url) as conn:
                    result=audit(conn=conn)
                self.assertTrue(result["required_columns_present"])
                self.assertFalse(result["atomic_ack_writer_certified"])
                adapter=DurablePilotAdapter(lambda:psycopg.connect(url),date(2026,11,30))
                self.assertEqual(adapter.read_intent("intraday-disposable"),("unknown",None))
                with self.assertRaises(DurableAdapterBlocked):
                    adapter.mark_unknown("intraday-disposable")
                with self.assertRaises(DurableAdapterBlocked):
                    adapter.record_ack("intraday-disposable",{"client_order_id":"intraday-disposable","broker_order_id":"broker-1"})
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute("""SELECT i.state,i.broker_order_id,i.version,s.trading_blocked
                            FROM intraday_paper.order_intents i JOIN intraday_paper.sessions s
                            ON i.session_date=s.session_date WHERE i.client_order_id='intraday-disposable'""")
                        self.assertEqual(cur.fetchone(),("unknown",None,0,True))
            finally:
                with setup.cursor() as cur:cur.execute("DROP SCHEMA intraday_paper CASCADE")
if __name__=="__main__":unittest.main()
