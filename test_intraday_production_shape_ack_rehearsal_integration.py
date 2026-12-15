"""Real disposable PostgreSQL tests for production-shaped acknowledgment writer."""
import os,secrets,unittest
from datetime import date
from intraday_paper_durable_order_evidence import PAPER
from intraday_production_shape_ack_rehearsal import persist,RehearsalBlocked
class AckRehearsalIntegration(unittest.TestCase):
    def test_commit_rollback_block_and_replay(self):
        url=os.environ.get("INTRADAY_SCHEMA_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_SCHEMA_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        day=date(2026,11,30)
        client="intraday-ack-"+secrets.token_hex(5)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("CREATE TABLE {}.sessions (session_date DATE PRIMARY KEY,trading_blocked BOOLEAN NOT NULL)").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("""CREATE TABLE {}.order_intents
                        (client_order_id TEXT PRIMARY KEY,session_date DATE NOT NULL REFERENCES {}.sessions(session_date),
                        state TEXT NOT NULL,broker_order_id TEXT,version BIGINT NOT NULL)""").format(sql.Identifier(schema),sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.sessions VALUES (%s,TRUE)").format(sql.Identifier(schema)),(day,))
                    cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,day))
                calls=[]
                def get(path):
                    calls.append(path)
                    return {"id":"broker-ack","client_order_id":client,"status":"filled"}
                def invoke(**kw):
                    with psycopg.connect(url) as conn:
                        return persist(conn=conn,schema=schema,session_date=day,
                            client_order_id=client,broker_base=PAPER,account_verified=True,
                            get=get,**kw)
                with self.assertRaises(RehearsalBlocked):
                    with psycopg.connect(url) as conn:
                        persist(conn=conn,schema="intraday_paper",session_date=day,
                            client_order_id=client,broker_base=PAPER,account_verified=True,get=get)
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("UPDATE {}.sessions SET trading_blocked=FALSE").format(sql.Identifier(schema)))
                with self.assertRaises(RehearsalBlocked):invoke()
                self.assertEqual(calls,[])
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("UPDATE {}.sessions SET trading_blocked=TRUE").format(sql.Identifier(schema)))
                def timeout(_):
                    raise TimeoutError("injected")
                with psycopg.connect(url) as conn:
                    with self.assertRaises(RehearsalBlocked):
                        persist(conn=conn,schema=schema,session_date=day,client_order_id=client,
                            broker_base=PAPER,account_verified=True,get=timeout)
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("unknown",None,0))
                result=invoke()
                self.assertEqual((result["durable_state"],result["version"]),("filled",1))
                self.assertFalse(result["production_ack_writes_enabled"])
                with self.assertRaises(RehearsalBlocked):invoke()
                self.assertEqual(len(calls),1)
                with psycopg.connect(url) as conn:
                    with conn.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("filled","broker-ack",1))
            finally:
                with setup.cursor() as cur:cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
if __name__=="__main__":unittest.main()
