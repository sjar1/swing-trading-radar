import unittest
from swing_options_pending_diagnostic import pending_order_diagnostic

class TestPendingOrderDiagnostic(unittest.TestCase):
    def test_simple_buy_limit_estimate_not_approval(self):
        r=pending_order_diagnostic([{"asset_class":"us_equity","side":"buy","type":"limit","qty":"10","filled_qty":"2","limit_price":"15"}],"1000")
        self.assertEqual(r["pending_simple_buy_limits_priced_count"],1)
        self.assertTrue(r["pending_simple_buy_limit_notional_over_10pct_equity"])
        self.assertFalse(r["pending_order_reservations_verified"])
    def test_stop_exit_not_counted_as_new_buy(self):
        r=pending_order_diagnostic([{"asset_class":"us_equity","side":"sell","type":"stop","qty":"10","stop_price":"10"}],"1000")
        self.assertEqual(r["pending_orders_unpriced_count"],1)
    def test_bracket_group_not_double_counted(self):
        r=pending_order_diagnostic([{"asset_class":"us_equity","side":"buy","type":"limit","order_class":"bracket","qty":"10","limit_price":"10"}],"1000")
        self.assertEqual(r["pending_simple_buy_limits_priced_count"],0)
    def test_invalid_partial_fill_unpriced(self):
        r=pending_order_diagnostic([{"asset_class":"us_equity","side":"buy","type":"limit","qty":"10","filled_qty":"11","limit_price":"10"}],"1000")
        self.assertEqual(r["pending_orders_unpriced_count"],1)
    def test_bad_equity_fails_closed(self):
        with self.assertRaises(ValueError):
            pending_order_diagnostic([],"NaN")

if __name__=="__main__":
    unittest.main()
