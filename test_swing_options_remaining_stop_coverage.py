import unittest
from swing_options_stop_coverage import stop_coverage_diagnostic as audit

class TestRemainingStopCoverage(unittest.TestCase):
    def p(self,qty="10",symbol="A"):
        return [{"asset_class":"us_equity","symbol":symbol,"qty":qty}]
    def o(self,qty="10",filled="0",**extra):
        return [{"symbol":"A","side":"sell","type":"stop","qty":qty,"filled_qty":filled,**extra}]
    def test_partial_fill_reduces_coverage(self):
        r=audit(self.p(),self.o("10","3"))
        self.assertEqual(r["equity_positions_partially_stop_covered_count"],1)
        self.assertEqual(r["partially_filled_stop_orders_count"],1)
    def test_remaining_matches(self):
        self.assertEqual(audit(self.p("7"),self.o("10","3"))["equity_positions_stop_quantity_matched_count"],1)
    def test_overfill_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o("10","11"))["positions_stop_coverage_ambiguous_count"],1)
    def test_negative_fill_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o("10","-1"))["positions_stop_coverage_ambiguous_count"],1)
    def test_fully_filled_open_stop_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o("10","10"))["positions_stop_coverage_ambiguous_count"],1)
    def test_grouped_stop_ambiguous(self):
        r=audit(self.p(),self.o(order_class="oco"))
        self.assertEqual(r["grouped_or_linked_stop_orders_unreconciled_count"],1)
        self.assertEqual(r["positions_stop_coverage_ambiguous_count"],1)
    def test_parent_stop_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o(parent_order_id="parent"))["positions_stop_coverage_ambiguous_count"],1)
    def test_nested_stop_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o(legs=[{"id":"leg"}]))["positions_stop_coverage_ambiguous_count"],1)
    def test_wrong_asset_class_ambiguous(self):
        self.assertEqual(audit(self.p(),self.o(asset_class="us_option"))["positions_stop_coverage_ambiguous_count"],1)
    def test_duplicate_position_symbol_ambiguous(self):
        self.assertEqual(audit(self.p()+self.p(),self.o())["positions_stop_coverage_ambiguous_count"],2)
    def test_short_stop_buy(self):
        o=self.o()[0]
        o["side"]="buy"
        self.assertEqual(audit(self.p("-10"),[o])["equity_positions_stop_quantity_matched_count"],1)
    def test_two_remaining_stops(self):
        orders=self.o("6","1")+self.o("6","1")
        self.assertEqual(audit(self.p(),orders)["equity_positions_stop_quantity_matched_count"],1)
    def test_partial_and_oversubscribed(self):
        self.assertEqual(audit(self.p(),self.o("15","2"))["equity_positions_oversubscribed_stop_count"],1)
    def test_missing_stop(self):
        self.assertEqual(audit(self.p(),[])["equity_positions_without_stop_count"],1)
    def test_canceled_stop_not_counted_as_protection(self):
        self.assertEqual(audit(self.p(),self.o(status="canceled"))["positions_stop_coverage_ambiguous_count"],1)
    def test_pending_cancel_stop_not_certified(self):
        self.assertEqual(audit(self.p(),self.o(status="pending_cancel"))["positions_stop_coverage_ambiguous_count"],1)
    def test_trailing_stop_not_fixed_protection(self):
        self.assertEqual(audit(self.p(),self.o(type="trailing_stop"))["positions_stop_coverage_ambiguous_count"],1)
    def test_boolean_stop_quantity_rejected(self):
        self.assertEqual(audit(self.p(),self.o(qty=True))["positions_stop_coverage_ambiguous_count"],1)
    def test_no_certification(self):
        r=audit(self.p(),self.o())
        self.assertFalse(r["stop_order_linkage_verified"])
        self.assertFalse(r["execution_ready"])

if __name__=="__main__":unittest.main()
