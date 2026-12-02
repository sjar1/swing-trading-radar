import unittest
from swing_options_risk_diagnostic import exposure_diagnostic

class TestRiskDiagnostic(unittest.TestCase):
    def test_simple_stop_estimate_does_not_certify(self):
        r = exposure_diagnostic([{"symbol":"A","asset_class":"us_equity","qty":"10","avg_entry_price":"20"}],
                                [{"symbol":"A","side":"sell","type":"stop","qty":"10","stop_price":"18"}], "1000")
        self.assertEqual(r["stock_positions_with_simple_stop_estimate"], 1)
        self.assertFalse(r["estimated_risk_is_complete"])
        self.assertFalse(r["execution_ready"])
    def test_excessive_estimate_flag(self):
        r = exposure_diagnostic([{"symbol":"A","asset_class":"us_equity","qty":"10","avg_entry_price":"20"}],
                                [{"symbol":"A","side":"sell","type":"stop","qty":"10","stop_price":"10"}], "1000")
        self.assertTrue(r["simple_entry_to_stop_estimate_exceeds_6pct_equity"])
    def test_missing_stop_is_unpriced(self):
        r = exposure_diagnostic([{"symbol":"A","asset_class":"us_equity","qty":"10","avg_entry_price":"20"}], [], "1000")
        self.assertEqual(r["positions_without_simple_stop_estimate"], 1)
        self.assertFalse(r["simple_entry_to_stop_estimate_computed"])
    def test_duplicate_stops_fail_closed(self):
        p = [{"symbol":"A","asset_class":"us_equity","qty":"10","avg_entry_price":"20"}]
        o = [{"symbol":"A","side":"sell","type":"stop","qty":"10","stop_price":"18"}] * 2
        self.assertEqual(exposure_diagnostic(p, o, "1000")["positions_without_simple_stop_estimate"], 1)
    def test_invalid_equity_rejected(self):
        with self.assertRaises(ValueError):
            exposure_diagnostic([], [], "NaN")

if __name__ == "__main__":
    unittest.main()
