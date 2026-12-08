"""Disposable-only PostgreSQL constraint, role and uncommitted-connection-loss checks.

This is a simulation of connection loss before commit, not an OS kill or
production permission audit. All broker GET responses are injected.
"""
import os,secrets,unittest
from datetime import date
from intraday_paper_durable_order_evidence import PAPER
from intraday_production_shape_ack_rehearsal import persist,RehearsalBlocked

class AckConstraintsRolesRecovery(unittest.TestCase):
    def test_constraints_role_denial_and_connection_loss(self):
        url=os.environ.get("INTRADAY_SCHEMA_TEST_DATABASE_URL")
        if not url or os.environ.get("INTRADAY_SCHEMA_TEST_DISPOSABLE")!="YES":
            self.skipTest("disposable PostgreSQL not configured")
        import psycopg
        from psycopg import sql
        schema="intraday_test_"+secrets.token_hex(8)
        role="intraday_audit_"+secrets.token_hex(6)
        client="intraday-crash-"+secrets.token_hex(6)
        day=date(2026,11,30)
        calls=[]
        def get(path):
            calls.append(path)
            return {"id":"broker-crash","client_order_id":client,"status":"filled"}
        def run(conn):
            return persist(conn=conn,schema=schema,session_date=day,client_order_id=client,
                           broker_base=PAPER,account_verified=True,get=get)
        with psycopg.connect(url,autocommit=True) as setup:
            with setup.cursor() as cur:
                cur.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
                cur.execute(sql.SQL("CREATE ROLE {} NOLOGIN").format(sql.Identifier(role)))
            try:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("""CREATE TABLE {}.sessions
                        (session_date DATE PRIMARY KEY,trading_blocked BOOLEAN NOT NULL)""").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("""CREATE TABLE {}.order_intents (
                        client_order_id TEXT PRIMARY KEY,
                        session_date DATE NOT NULL REFERENCES {}.sessions(session_date),
                        state TEXT NOT NULL CHECK (state IN ('unknown','filled')),
                        broker_order_id TEXT,
                        version BIGINT NOT NULL CHECK (version >= 0),
                        CONSTRAINT ack_identity CHECK (state='unknown' OR broker_order_id IS NOT NULL))""").format(sql.Identifier(schema),sql.Identifier(schema)))
                    cur.execute(sql.SQL("INSERT INTO {}.sessions VALUES (%s,TRUE)").format(sql.Identifier(schema)),(day,))
                    cur.execute(sql.SQL("INSERT INTO {}.order_intents VALUES (%s,%s,'unknown',NULL,0)").format(sql.Identifier(schema)),(client,day))
                # Constraints reject invalid durable records without changing the intent.
                for statement in [
                    sql.SQL("UPDATE {}.order_intents SET version=-1 WHERE client_order_id=%s").format(sql.Identifier(schema)),
                    sql.SQL("UPDATE {}.order_intents SET state='filled' WHERE client_order_id=%s").format(sql.Identifier(schema)),
                ]:
                    with self.assertRaises(psycopg.errors.CheckViolation):
                        with psycopg.connect(url) as conn:
                            with conn.cursor() as cur:cur.execute(statement,(client,))
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(schema),sql.Identifier(role)))
                    cur.execute(sql.SQL("GRANT SELECT ON {}.sessions, {}.order_intents TO {}").format(sql.Identifier(schema),sql.Identifier(schema),sql.Identifier(role)))
                # SET ROLE emulates a restricted connection with SELECT but no UPDATE.
                # PostgreSQL SELECT FOR UPDATE needs UPDATE privilege too, so
                # permission failure occurs BEFORE any injected broker GET.
                with psycopg.connect(url) as restricted:
                    with restricted.cursor() as cur:
                        cur.execute(sql.SQL("SET ROLE {}").format(sql.Identifier(role)))
                        cur.execute(sql.SQL("SELECT state FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("unknown",))
                    with self.assertRaises(RehearsalBlocked):run(restricted)
                self.assertEqual(len(calls),0)
                # Begin an OUTER transaction explicitly, so persist uses a
                # nested savepoint. Closing the connection without COMMIT
                # must discard the order ACK despite the savepoint release.
                interrupted=psycopg.connect(url)
                try:
                    with interrupted.cursor() as cur:
                        cur.execute("BEGIN")
                    result=run(interrupted)
                    self.assertEqual(result["version"],1)
                finally:
                    interrupted.close()
                with psycopg.connect(url) as observer:
                    with observer.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("unknown",None,0))
                with psycopg.connect(url) as recovered:
                    self.assertEqual(run(recovered)["version"],1)
                with psycopg.connect(url) as observer:
                    with observer.cursor() as cur:
                        cur.execute(sql.SQL("SELECT state,broker_order_id,version FROM {}.order_intents WHERE client_order_id=%s").format(sql.Identifier(schema)),(client,))
                        self.assertEqual(cur.fetchone(),("filled","broker-crash",1))
                with psycopg.connect(url) as replay:
                    with self.assertRaises(RehearsalBlocked):run(replay)
                self.assertEqual(len(calls),2)
            finally:
                with setup.cursor() as cur:
                    cur.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
                    cur.execute(sql.SQL("DROP ROLE {}").format(sql.Identifier(role)))
if __name__=="__main__":unittest.main()
