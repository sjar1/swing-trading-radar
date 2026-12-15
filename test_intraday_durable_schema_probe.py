"""Offline tests for the read-only Supabase durable schema probe."""
import sys,types,unittest
from unittest.mock import patch
from intraday_durable_schema_probe import inspect,REQUIRED
from intraday_durable_fill_reconciliation import DurableFillBlocked

class Cursor:
    def __init__(self,rows,count):
        self.rows=rows;self.count=count;self.queries=[]
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def execute(self,q,*args):self.queries.append(q)
    def fetchall(self):return self.rows
    def fetchone(self):return self.count

class Connection:
    def __init__(self,cur):self.cur=cur
    def __enter__(self):return self
    def __exit__(self,*a):return False
    def cursor(self):return self.cur

class Tests(unittest.TestCase):
    def fake(self,rows,count=(0,)):
        cur=Cursor(rows,count)
        return cur,patch.dict(sys.modules,{"psycopg":types.SimpleNamespace(connect=lambda *a,**kw:Connection(cur))})
    def rows(self):
        return [(table,col) for table,cols in REQUIRED.items() for col in cols]
    def test_schema_readable_and_execution_blocked(self):
        cur,mock=self.fake(self.rows())
        with mock:result=inspect("opaque")
        self.assertEqual(result["status"],"durable_schema_readable")
        self.assertFalse(result["execution_enabled"])
        self.assertEqual(result["broker_writes"],0)
        self.assertTrue(cur.queries[0].startswith("SET TRANSACTION READ ONLY"))
    def test_missing_table_fails_closed(self):
        rows=[r for r in self.rows() if r[0]!="order_events"]
        _,mock=self.fake(rows)
        with mock,self.assertRaisesRegex(DurableFillBlocked,"durable_schema_incomplete:order_events"):
            inspect("opaque")
    def test_unreadable_session_gate_fails_closed(self):
        _,mock=self.fake(self.rows(),None)
        with mock,self.assertRaisesRegex(DurableFillBlocked,"session_gate_unreadable"):
            inspect("opaque")
    def test_missing_url(self):
        with self.assertRaisesRegex(DurableFillBlocked,"database_url_required"):
            inspect("")
if __name__=="__main__":unittest.main()
