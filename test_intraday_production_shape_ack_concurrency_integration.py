"""Disposable PostgreSQL concurrency and privilege regression tests.

No production schema, production credentials, or broker transport.
"""
import os,secrets,unittest
from datetime import date
from intraday_paper_durable_order_evidence import PAPER
from intraday_production_shape_ack_rehearsal import persist,RehearsalBlocked

class AckConcurrencyPermissions(unittest.TestCase):
    def test_lock_timeout_readonly_and_recovery(self):
        url=os.environ.get("INTRADAY_SCHEMA_TEST_DATABASE_URL")
        if os.environ.get("INTRADAY_SCHEMA_TEST_DISPOSABLE")!="YES" or not url:
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        client="intraday-lock-"+secrets.token_hex(6)
        day=date(2026,11,30)
        calls=[]
        def get(path):
            calls.append(path)
            return {"id":"broker-lock","client_order_id":client,"status":"filled"}
        def run(conn):
            return persist(conn=conn,schema=schema,session_date=day,client_order_id=client,
                           broker_base=PAPER,account_verified=True,get=get)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.sessions (session_date DATE PRIMARY KEY,trading_blocked BOOLEAN NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("""CREATE TABLE {}.order_intents (
                        client_order_id TEXT PRIMARY KEY,session_date DATE NOT NULL
                        REFERENCES {}.sessions(session_date),state TEXT NOT NULL,
                        broker_order_id TEXT,version BIGINT NOT NULL)""").format(sql.Identifier(schema),sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.sessions VALUES (%s,TRUE)").format(sql.Identifier(schema)),(day,))
                    cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,day))
                # Independent transaction owns the row lock: a second writer
                # times out before any broker GET or state change.
                with psycopg.connect(url) as locker:
                    with locker.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state FROM {}.order_intents WHERE client_order_id=%s FOR UPDATE").format(sql.Identifier(schema)),(client,))
                    with psycopg.connect(url) as contender:
                        with contender.cursor() as cur:cur.execute("SET lock_timeout = '150ms'")
                        with self.assertRaises(RehearsalBlocked):run(contender)
                    self.assertEqual(calls,[])
                    locker.rollback()
                # Database-level read-only enforcement also prevents ACK writes.
                with psycopg.connect(url) as readonly:
                    with readonly.cursor() as cur:cur.execute("SET default_transaction_read_only = on")
                    with self.assertRaises(RehearsalBlocked):run(readonly)
                self.assertEqual(len(calls),1)
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("unknown",None,0))
                with psycopg.connect(url) as conn:
                    result=run(conn)
                self.assertEqual((result["durable_state"],result["version"]),("filled",1))
                with psycopg.connect(url) as conn:
                    with self.assertRaises(RehearsalBlocked):run(conn)
                self.assertEqual(len(calls),2)
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("filled","broker-lock",1))
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
