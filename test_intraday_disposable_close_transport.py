import unittest
from intraday_disposable_close_transport import close_once,CloseTransportBlocked,PAPER
SCHEMA="intraday_test_0123456789abcdef"
def run(**overrides):
    events=[]
    def persist(*args):
        events.append(("persist",args))
        return True
    def post(path,payload):
        events.append(("post",path,payload))
        return {"id":"broker-close-1","client_order_id":payload["client_order_id"]}
    kw=dict(schema=SCHEMA,exit_id="intraday-exit-1",
        client_order_id="intraday-close-1",symbol="AAPL",position_qty="1",
        broker_base=PAPER,account_verified=True,exclusive_account_verified=True,
        position_ownership_verified=True,protective_orders_terminal_verified=True,
        open_order_ids=[],mark_close_unknown=persist,post=post)
    kw.update(overrides)
    return events,close_once(**kw)
class DisposableCloseTransportTests(unittest.TestCase):
    def test_durable_before_broker(self):
        events,result=run()
        self.assertEqual([e[0] for e in events],["persist","post"])
        self.assertEqual(events[1][2]["side"],"sell")
        self.assertEqual(events[1][2]["qty"],"1")
        self.assertFalse(result["flat_verified"])
        self.assertFalse(result["retry_close"])
    def test_production_schema_blocked(self):
        with self.assertRaises(CloseTransportBlocked):run(schema="intraday_paper")
    def test_live_base_blocked(self):
        with self.assertRaises(CloseTransportBlocked):run(broker_base="https://api.alpaca.markets")
    def test_account_unverified(self):
        with self.assertRaises(CloseTransportBlocked):run(account_verified=False)
    def test_account_exclusivity_unverified(self):
        with self.assertRaises(CloseTransportBlocked):run(exclusive_account_verified=False)
    def test_position_ownership_unverified(self):
        with self.assertRaises(CloseTransportBlocked):run(position_ownership_verified=False)
    def test_protective_orders_unverified(self):
        with self.assertRaises(CloseTransportBlocked):run(protective_orders_terminal_verified=False)
    def test_open_order_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(open_order_ids=["protective-1"])
    def test_unverified_open_order_snapshot_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(open_order_ids=None)
    def test_fractional_quantity_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(position_qty="0.5")
    def test_multiple_shares_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(position_qty="2")
    def test_invalid_quantity_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(position_qty="NaN")
    def test_wrong_symbol_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(symbol="TSLA")
    def test_false_persistence_never_posts(self):
        calls=[]
        with self.assertRaises(CloseTransportBlocked):run(mark_close_unknown=lambda *args:False,post=lambda *args:calls.append(args))
        self.assertEqual(calls,[])
    def test_persistence_error_never_posts(self):
        calls=[]
        def fail(*_):raise RuntimeError()
        with self.assertRaises(CloseTransportBlocked):run(mark_close_unknown=fail,post=lambda *args:calls.append(args))
        self.assertEqual(calls,[])
    def test_timeout_never_retries(self):
        calls=[]
        def fail(*args):calls.append(args);raise TimeoutError()
        with self.assertRaisesRegex(CloseTransportBlocked,"never_retry"):run(post=fail)
        self.assertEqual(len(calls),1)
    def test_wrong_ack_never_retries(self):
        calls=[]
        def wrong(path,payload):calls.append(path);return {"id":"other","client_order_id":"intraday-other"}
        with self.assertRaisesRegex(CloseTransportBlocked,"never_retry"):run(post=wrong)
        self.assertEqual(len(calls),1)
    def test_no_ack_never_retries(self):
        with self.assertRaises(CloseTransportBlocked):run(post=lambda *args:None)
    def test_invalid_client_id_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(client_order_id="not-owned")
    def test_invalid_exit_id_blocks(self):
        with self.assertRaises(CloseTransportBlocked):run(exit_id="not-owned")
if __name__=="__main__":unittest.main()
