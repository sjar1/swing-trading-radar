import unittest
from unittest.mock import Mock
from datetime import date
from intraday_single_order_db_adapter import DurablePilotAdapter,DurableAdapterBlocked

from intraday_single_order_lifecycle import execute_one


def make_adapter(conn, account_id="paper-bot2"):
    return DurablePilotAdapter(lambda: conn, date(2026, 11, 30),
                               fetch_paper_account=lambda: {"id": account_id})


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
        conn=Conn([("paper-bot2",), ("reserved", None)])
        adapter=make_adapter(conn)
        self.assertEqual(adapter.read_intent("intraday-test"),("reserved",None))
        self.assertIn("SET TRANSACTION READ ONLY",conn.cursor_obj.sql[0][0])
        self.assertIn("trading_blocked = TRUE", conn.cursor_obj.sql[2][0])
        self.assertEqual(conn.cursor_obj.sql[2][1][-1], "paper-bot2")
    def test_missing_intent_fails_closed(self):
        adapter=make_adapter(Conn([("paper-bot2",), None]))
        with self.assertRaises(DurableAdapterBlocked):adapter.read_intent("intraday-test")
    def test_wrong_or_missing_binding_stops_before_submission(self):
        for binding in (("paper-bot1",), None):
            with self.subTest(binding=binding):
                conn = Conn([binding])
                adapter = make_adapter(conn)
                mark_unknown = Mock()
                post = Mock()
                with self.assertRaisesRegex(DurableAdapterBlocked, "paper_account_binding_mismatch"):
                    execute_one(
                        payload={"client_order_id": "intraday-test"},
                        account_isolated=True, flatten_executor_verified=True,
                        session_authorized=True, read_intent=adapter.read_intent,
                        mark_unknown=mark_unknown, record_ack=Mock(), post=post,
                    )
                self.assertEqual(len(conn.cursor_obj.sql), 2)
                mark_unknown.assert_not_called()
                post.assert_not_called()

    def test_missing_broker_identity_stops_before_database_access(self):
        conn = Conn([])
        with self.assertRaisesRegex(DurableAdapterBlocked, "paper_account_identity_missing"):
            make_adapter(conn, None).read_intent("intraday-test")
        self.assertEqual(conn.cursor_obj.sql, [])

    def test_ack_cannot_be_inferred_from_transport(self):
        adapter=make_adapter(Conn([]))
        with self.assertRaisesRegex(DurableAdapterBlocked,"broker_status_observation_required"):
            adapter.record_ack("intraday-test",{"client_order_id":"intraday-test","broker_order_id":"broker-1"})
    def test_mismatched_ack_fails_closed(self):
        adapter=make_adapter(Conn([]))
        with self.assertRaisesRegex(DurableAdapterBlocked,"ack_identity_mismatch"):
            adapter.record_ack("intraday-test",{"client_order_id":"wrong","broker_order_id":"broker-1"})

if __name__=="__main__":unittest.main()
