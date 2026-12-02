import unittest
from swing_options_risk_diagnostic import exposure_diagnostic as audit

class TestRiskEstimateReconciliation(unittest.TestCase):
    def p(self,**kw):
        return dict({"asset_class":"us_equity","symbol":"F","qty":"10","avg_entry_price":"12"},**kw)
    def o(self,**kw):
        return dict({"asset_class":"us_equity","symbol":"F","type":"stop","side":"sell","qty":"10","stop_price":"11"},**kw)
    def run_audit(self,p=None,o=None):
        return audit([p if p is not None else self.p()],[o if o is not None else self.o()],"5000")
    def test_valid_simple_estimate_not_certified(self):
        r=self.run_audit()
        self.assertEqual(r["stock_positions_with_simple_stop_estimate"],1)
        self.assertFalse(r["estimated_risk_is_complete"])
    def test_partial_fill_uncovered(self):
        r=self.run_audit(o=self.o(filled_qty="2"))
        self.assertEqual(r["positions_without_simple_stop_estimate"],1)
    def test_partial_fill_exact_remaining(self):
        r=self.run_audit(o=self.o(qty="12",filled_qty="2"))
        self.assertEqual(r["stock_positions_with_simple_stop_estimate"],1)
    def test_overfill_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(filled_qty="11"))["positions_without_simple_stop_estimate"],1)
    def test_negative_fill_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(filled_qty="-1"))["positions_without_simple_stop_estimate"],1)
    def test_profit_side_stop_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(stop_price="13"))["positions_without_simple_stop_estimate"],1)
    def test_equal_entry_stop_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(stop_price="12"))["positions_without_simple_stop_estimate"],1)
    def test_grouped_order_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(order_class="bracket"))["positions_without_simple_stop_estimate"],1)
    def test_linked_order_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(parent_order_id="abc"))["positions_without_simple_stop_estimate"],1)
    def test_nested_order_rejected(self):
        self.assertEqual(self.run_audit(o=self.o(legs=[{"id":"a"}]))["positions_without_simple_stop_estimate"],1)
    def test_duplicate_position_rejected(self):
        r=audit([self.p(),self.p()],[self.o()],"5000")
        self.assertEqual(r["positions_without_simple_stop_estimate"],2)
    def test_short_position_not_priced(self):
        self.assertEqual(self.run_audit(p=self.p(qty="-10"))["positions_without_simple_stop_estimate"],1)
    def test_stop_limit_not_priced(self):
        self.assertEqual(self.run_audit(o=self.o(type="stop_limit"))["positions_without_simple_stop_estimate"],1)
    def test_wrong_asset_class_not_priced(self):
        self.assertEqual(self.run_audit(o=self.o(asset_class="us_option"))["positions_without_simple_stop_estimate"],1)
    def test_oversized_risk_flag(self):
        r=audit([self.p(qty="100",avg_entry_price="15")],[self.o(qty="100",stop_price="10")],"5000")
        self.assertTrue(r["simple_entry_to_stop_estimate_exceeds_6pct_equity"])
    def test_invalid_equity(self):
        with self.assertRaises(ValueError):audit([self.p()],[self.o()],"NaN")
    def test_bad_positions(self):
        with self.assertRaises(ValueError):audit([None],[],"5000")
    def test_bad_orders(self):
        with self.assertRaises(ValueError):audit([],[None],"5000")

if __name__=="__main__":unittest.main()
