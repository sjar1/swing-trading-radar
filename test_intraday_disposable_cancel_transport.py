import unittest
from intraday_disposable_cancel_transport import cancel_once,CancelTransportBlocked,PAPER

SCHEMA="intraday_test_0123456789abcdef"
def run(**overrides):
    events=[]
    def persist(*args):
        events.append(("persist",args))
        return True
    def delete(path):
        events.append(("delete",path))
        return 204
    kwargs=dict(schema=SCHEMA,exit_id="intraday-exit",order_id="broker-1",
        client_order_id="intraday-client",broker_base=PAPER,
        account_verified=True,exclusive_account_verified=True,
        order_ownership_verified=True,mark_cancel_unknown=persist,delete=delete)
    kwargs.update(overrides)
    return events,cancel_once(**kwargs)
class DisposableCancelTransportTests(unittest.TestCase):
    def test_persist_before_delete(self):
        events,result=run()
        self.assertEqual([x[0] for x in events],["persist","delete"])
        self.assertFalse(result["cancel_confirmed"])
        self.assertFalse(result["retry_cancel"])
    def test_none_response_accepted_but_not_confirmed(self):
        _,r=run(delete=lambda _:None)
        self.assertFalse(r["cancel_confirmed"])
    def test_production_schema_blocked(self):
        with self.assertRaises(CancelTransportBlocked):run(schema="intraday_paper")
    def test_live_base_blocked(self):
        with self.assertRaises(CancelTransportBlocked):run(broker_base="https://api.alpaca.markets")
    def test_account_unverified(self):
        with self.assertRaises(CancelTransportBlocked):run(account_verified=False)
    def test_exclusive_use_unverified(self):
        with self.assertRaises(CancelTransportBlocked):run(exclusive_account_verified=False)
    def test_ownership_unverified(self):
        with self.assertRaises(CancelTransportBlocked):run(order_ownership_verified=False)
    def test_bad_order_id(self):
        with self.assertRaises(CancelTransportBlocked):run(order_id="../positions")
    def test_bad_client_id(self):
        with self.assertRaises(CancelTransportBlocked):run(client_order_id="other")
    def test_bad_exit_id(self):
        with self.assertRaises(CancelTransportBlocked):run(exit_id="other")
    def test_missing_durable_callback(self):
        with self.assertRaises(CancelTransportBlocked):run(mark_cancel_unknown=None)
    def test_false_durable_callback_prevents_delete(self):
        events=[]
        def delete(_):events.append("delete")
        with self.assertRaises(CancelTransportBlocked):run(mark_cancel_unknown=lambda *args:False,delete=delete)
        self.assertEqual(events,[])
    def test_durable_exception_prevents_delete(self):
        events=[]
        def fail(*_):raise RuntimeError()
        def delete(_):events.append("delete")
        with self.assertRaises(CancelTransportBlocked):run(mark_cancel_unknown=fail,delete=delete)
        self.assertEqual(events,[])
    def test_network_timeout_does_not_retry(self):
        count=[]
        def fail(path):count.append(path);raise TimeoutError()
        with self.assertRaisesRegex(CancelTransportBlocked,"never_retry"):run(delete=fail)
        self.assertEqual(len(count),1)
    def test_unexpected_response_does_not_retry(self):
        count=[]
        def bad(path):count.append(path);return 500
        with self.assertRaisesRegex(CancelTransportBlocked,"never_retry"):run(delete=bad)
        self.assertEqual(len(count),1)
if __name__=="__main__":unittest.main()
