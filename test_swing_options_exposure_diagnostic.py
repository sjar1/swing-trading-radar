import unittest
from swing_options_exposure_diagnostic import options_exposure_diagnostic

class TestOptionsExposure(unittest.TestCase):
    def test_empty_is_not_certified(self):
        r=options_exposure_diagnostic([],[])
        self.assertEqual(r["pending_option_orders_count"],0)
        self.assertFalse(r["existing_options_allocation_verified"])
    def test_long_option_price_units_unverified(self):
        r=options_exposure_diagnostic([{"asset_class":"us_option","side":"long","qty":"1","avg_entry_price":"2"}],[])
        self.assertEqual(r["existing_long_option_positions_count"],1)
        self.assertEqual(r["option_positions_with_unverified_price_units_count"],1)
    def test_short_option_unclassified_risk(self):
        r=options_exposure_diagnostic([{"asset_class":"us_option","side":"short","qty":"-1"}],[])
        self.assertEqual(r["existing_short_or_unclassified_option_positions_count"],1)
    def test_pending_option_order_unreserved(self):
        r=options_exposure_diagnostic([],[{"asset_class":"us_option","side":"buy","type":"limit"}])
        self.assertEqual(r["option_orders_without_verified_reservations_count"],1)
        self.assertFalse(r["pending_order_reservations_verified"])
    def test_malformed_fails_closed(self):
        with self.assertRaises(ValueError):
            options_exposure_diagnostic([None],[])

if __name__=="__main__":
    unittest.main()
