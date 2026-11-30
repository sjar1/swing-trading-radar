import unittest
from datetime import date
from intraday_single_order_db_adapter import DurablePilotAdapter,DurableAdapterBlocked

class Cursor:
    def __init__(self,rows):self.rows=rows;self.sql=[]
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def execute(self,query,params=None):self.sql.append((query,params))
    def fetchone(self):return self.rows.pop(0)
class Conn:
    def __init__(self,rows):self.cursor_obj=Cursor(rows)
    def __enter__(self):return self
    def __exit__(self,*args):return False
    def cursor(self):return self.cursor_obj
class AdapterTests(unittest.TestCase):
    def test_reads_existing_blocked_session_only(self):
        conn=Conn([("reserved",None)])
        adapter=DurablePilotAdapter(lambda:conn,date(2026,11,30))
        self.assertEqual(adapter.read_intent("intraday-test"),("reserved",None))
        self.assertIn("SET TRANSACTION READ ONLY",conn.cursor_obj.sql[0][0])
        self.assertIn("trading_blocked=TRUE",conn.cursor_obj.sql[1][0])
    def test_missing_intent_fails_closed(self):
        adapter=DurablePilotAdapter(lambda:Conn([None]),date(2026,11,30))
        with self.assertRaises(DurableAdapterBlocked):adapter.read_intent("intraday-test")
    def test_ack_cannot_be_inferred_from_transport(self):
        adapter=DurablePilotAdapter(lambda:Conn([]),date(2026,11,30))
        with self.assertRaisesRegex(DurableAdapterBlocked,"broker_status_observation_required"):
            adapter.record_ack("intraday-test",{"client_order_id":"intraday-test","broker_order_id":"broker-1"})
    def test_mismatched_ack_fails_closed(self):
        adapter=DurablePilotAdapter(lambda:Conn([]),date(2026,11,30))
        with self.assertRaisesRegex(DurableAdapterBlocked,"ack_identity_mismatch"):
            adapter.record_ack("intraday-test",{"client_order_id":"wrong","broker_order_id":"broker-1"})

if __name__=="__main__":unittest.main()
