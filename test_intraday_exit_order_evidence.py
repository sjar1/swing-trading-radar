import unittest
from intraday_exit_order_evidence import verify_terminal_orders,ExitOrderEvidenceBlocked

def order(status="canceled",**changes):
    d=dict(id="order-1",client_order_id="intraday-exit-1",symbol="AAPL",
           order_class="simple",status=status,qty="2",filled_qty="0",legs=None)
    d.update(changes)
    return d

def args(observed=None,**changes):
    d=dict(get=lambda path:observed if observed is not None else order(),
      broker_base="https://paper-api.alpaca.markets",account_verified=True,
      expected_symbol="AAPL",owned_order_ids=["order-1"],
      expected_client_order_ids={"order-1":"intraday-exit-1"})
    d.update(changes)
    return d

class ExitOrderEvidenceTests(unittest.TestCase):
    def test_canceled_verified_not_filled(self):
        r=verify_terminal_orders(**args())
        self.assertTrue(r["cancellation_verified"])
        self.assertFalse(r["fills_verified"])
        self.assertFalse(r["execution_enabled"])
    def test_filled_not_cancellation(self):
        r=verify_terminal_orders(**args(order("filled",filled_qty="2")))
        self.assertFalse(r["cancellation_verified"])
        self.assertFalse(r["flat_verified"])
    def test_partial_canceled_still_requires_fills(self):
        r=verify_terminal_orders(**args(order(filled_qty="1")))
        self.assertTrue(r["cancellation_verified"])
        self.assertFalse(r["fills_verified"])
    def test_open_order_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(order("partially_filled",filled_qty="1")))
    def test_client_identity_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(order(client_order_id="foreign")))
    def test_symbol_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(order(symbol="MSFT")))
    def test_nested_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(order(legs=[{"id":"child"}])))
    def test_bad_quantity_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(order(filled_qty="3")))
    def test_missing_mapping_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(expected_client_order_ids={}))
    def test_live_endpoint_blocks(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(broker_base="https://api.alpaca.markets"))
    def test_read_failure_blocks(self):
        def fail(path):raise TimeoutError()
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(get=fail))
    def test_order_path_rejected(self):
        with self.assertRaises(ExitOrderEvidenceBlocked):
            verify_terminal_orders(**args(owned_order_ids=["../positions"],
                expected_client_order_ids={"../positions":"intraday-exit-1"}))
if __name__=="__main__":unittest.main()
