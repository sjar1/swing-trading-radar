"""Disposable cross-tenant RLS behavior tests. Never touches Supabase."""
import os
import unittest
import psycopg

class IsolationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("INTRADAY_RLS_DISPOSABLE")!="YES" or os.getenv("INTRADAY_PAPER_ORDERS")!="0":
            raise RuntimeError("disposable_only")
        cls.host="localhost"
    def connect(self,role):
        return psycopg.connect(host=self.host,port=5432,dbname="postgres",
                               user=role,password="disposable-test-only",connect_timeout=5)
    def test_no_bypass_and_owner(self):
        for role in ("intraday_runtime","intraday_other"):
            with self.connect(role) as c:
                with c.cursor() as cur:
                    cur.execute("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user")
                    self.assertEqual(cur.fetchone(),(False,False))
                    cur.execute("SELECT pg_get_userbyid(relowner)=current_user FROM pg_class WHERE oid='intraday_paper.order_intents'::regclass")
                    self.assertFalse(cur.fetchone()[0])
    def test_isolation_and_cross_tenant_event(self):
        with self.connect("intraday_runtime") as c:
            with c.cursor() as cur:
                cur.execute("INSERT INTO intraday_paper.order_intents VALUES ('intraday-runtime','intraday_runtime','TEST','reserved')")
                cur.execute("INSERT INTO intraday_paper.order_events(client_order_id,account_id,broker_status) VALUES ('intraday-runtime','intraday_runtime','new')")
                with self.assertRaises(psycopg.Error):
                    with c.transaction():
                        cur.execute("INSERT INTO intraday_paper.order_intents VALUES ('intraday-invalid','intraday_other','TEST','reserved')")
        with self.connect("intraday_other") as c:
            with c.cursor() as cur:
                cur.execute("SELECT count(*) FROM intraday_paper.order_intents")
                self.assertEqual(cur.fetchone()[0],0)
                cur.execute("SELECT count(*) FROM intraday_paper.order_events")
                self.assertEqual(cur.fetchone()[0],0)
                cur.execute("INSERT INTO intraday_paper.order_intents VALUES ('intraday-other','intraday_other','TEST','reserved')")
                with self.assertRaises(psycopg.Error):
                    with c.transaction():
                        cur.execute("INSERT INTO intraday_paper.order_events(client_order_id,account_id,broker_status) VALUES ('intraday-runtime','intraday_other','new')")
        with self.connect("intraday_runtime") as c:
            with c.cursor() as cur:
                cur.execute("SELECT count(*) FROM intraday_paper.order_intents")
                self.assertEqual(cur.fetchone()[0],1)
                cur.execute("SELECT count(*) FROM intraday_paper.order_events")
                self.assertEqual(cur.fetchone()[0],1)
    def test_cannot_alter_schema(self):
        with self.connect("intraday_runtime") as c:
            with self.assertRaises(psycopg.Error):
                with c.cursor() as cur:
                    cur.execute("ALTER TABLE intraday_paper.order_intents DISABLE ROW LEVEL SECURITY")
if __name__=="__main__":
    unittest.main()
