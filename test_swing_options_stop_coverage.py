import unittest
from swing_options_stop_coverage import stop_coverage_diagnostic

class TestStopCoverage(unittest.TestCase):
    def p(self,qty="10"):
        return [{"symbol":"A","asset_class":"us_equity","qty":qty}]
    def o(self,qty,side="sell"):
        return [{"symbol":"A","type":"stop","side":side,"qty":qty}]
    def test_matched_not_certified(self):
        r=stop_coverage_diagnostic(self.p(),self.o("10"))
        self.assertEqual(r["equity_positions_stop_quantity_matched_count"],1)
        self.assertFalse(r["stop_order_linkage_verified"])
    def test_partial(self):
        self.assertEqual(stop_coverage_diagnostic(self.p(),self.o("5"))["equity_positions_partially_stop_covered_count"],1)
    def test_missing(self):
        self.assertEqual(stop_coverage_diagnostic(self.p(),[])["equity_positions_without_stop_count"],1)
    def test_oversubscribed(self):
        self.assertEqual(stop_coverage_diagnostic(self.p(),self.o("11"))["equity_positions_oversubscribed_stop_count"],1)
    def test_short_buy_stop(self):
        self.assertEqual(stop_coverage_diagnostic(self.p("-10"),self.o("10","buy"))["equity_positions_stop_quantity_matched_count"],1)
    def test_wrong_side_ambiguous(self):
        self.assertEqual(stop_coverage_diagnostic(self.p(),self.o("10","buy"))["positions_stop_coverage_ambiguous_count"],1)
    def test_invalid_qty_ambiguous(self):
        self.assertEqual(stop_coverage_diagnostic(self.p(),self.o("NaN"))["positions_stop_coverage_ambiguous_count"],1)
    def test_invalid_inventory(self):
        with self.assertRaises(ValueError):
            stop_coverage_diagnostic([None],[])

if __name__=="__main__":
    unittest.main()
