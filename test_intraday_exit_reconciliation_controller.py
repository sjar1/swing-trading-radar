import unittest
from intraday_exit_reconciliation_controller import reconcile,ExitReconciliationBlocked

def reader(orders=None,positions=None):
    def get(path):
        if path.startswith("/v2/orders?"):return orders if orders is not None else []
        if path=="/v2/positions":return positions if positions is not None else []
        raise AssertionError("unexpected broker endpoint")
    return get

def args(**overrides):
    a=dict(get=reader(positions=[{"symbol":"AAPL","qty":"1","side":"long"}]),
      broker_base="https://paper-api.alpaca.markets",account_verified=True,
      expected_symbol="AAPL",attributed_qty="1",owned_order_ids=[],
      state="cancel_confirmed")
    a.update(overrides)
    return a

class ExitReconciliationTests(unittest.TestCase):
    def test_close_requires_authorization(self):
        r=reconcile(**args())
        self.assertEqual(r["reason"],"close_requires_separate_explicit_authorization")
        self.assertEqual(r["broker_writes"],0)
    def test_missing_order_not_confirmed(self):
        r=reconcile(**args(state="cancel_unknown"))
        self.assertIsNone(r["suggested_event"])
        self.assertEqual(r["reason"],"order_absence_requires_terminal_order_status")
    def test_flat_requires_fills(self):
        r=reconcile(**args(state="close_unknown",attributed_qty="0",get=reader()))
        self.assertEqual(r["reason"],"flat_snapshot_requires_fill_history")
    def test_partial_fill_requires_history(self):
        r=reconcile(**args(previous_qty="2"))
        self.assertEqual(r["reason"],"partial_fill_requires_fill_history")
    def test_increase_blocks(self):
        with self.assertRaises(ExitReconciliationBlocked):reconcile(**args(previous_qty="0"))
    def test_unowned_order_blocks(self):
        with self.assertRaises(ExitReconciliationBlocked):
            reconcile(**args(get=reader(orders=[{"id":"other","symbol":"AAPL"}],positions=[{"symbol":"AAPL","qty":"1","side":"long"}])))
    def test_wrong_endpoint_blocks(self):
        with self.assertRaises(ExitReconciliationBlocked):reconcile(**args(broker_base="https://api.alpaca.markets"))
    def test_read_failure_blocks(self):
        def broken(path):raise TimeoutError()
        with self.assertRaises(ExitReconciliationBlocked):reconcile(**args(get=broken))
    def test_terminal_state_blocks(self):
        with self.assertRaises(ExitReconciliationBlocked):reconcile(**args(state="flat_verified"))
    def test_incomplete_orders_blocks(self):
        orders=[{"id":str(i),"symbol":"AAPL"} for i in range(500)]
        with self.assertRaises(ExitReconciliationBlocked):reconcile(**args(get=reader(orders=orders)))
if __name__=="__main__":unittest.main()
