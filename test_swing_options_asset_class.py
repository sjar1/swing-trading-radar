import unittest
from swing_options_asset_class import asset_class_diagnostic

class TestAssetClass(unittest.TestCase):
    def test_empty_is_not_risk_approval(self):
        r=asset_class_diagnostic([],[])
        self.assertTrue(r["all_inventory_asset_classes_recognized"])
        self.assertFalse(r["asset_class_options_risk_verified"])
    def test_known_stock(self):
        self.assertEqual(asset_class_diagnostic([{"asset_class":"us_equity"}],[])["unclassified_asset_positions_count"],0)
    def test_known_option(self):
        self.assertEqual(asset_class_diagnostic([],[{"asset_class":"us_option"}])["unclassified_asset_orders_count"],0)
    def test_missing_position_class(self):
        self.assertEqual(asset_class_diagnostic([{}],[])["unclassified_asset_positions_count"],1)
    def test_unknown_order_class(self):
        self.assertEqual(asset_class_diagnostic([],[{"asset_class":"other"}])["unclassified_asset_orders_count"],1)
    def test_crypto_separate(self):
        r=asset_class_diagnostic([{"asset_class":"crypto"}],[{"asset_class":"crypto"}])
        self.assertEqual(r["non_equity_crypto_positions_count"],1)
        self.assertEqual(r["non_equity_crypto_orders_count"],1)
    def test_invalid_inventory(self):
        with self.assertRaises(ValueError):
            asset_class_diagnostic([None],[])

if __name__=="__main__":
    unittest.main()
