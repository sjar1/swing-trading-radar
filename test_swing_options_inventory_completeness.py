import unittest
from swing_options_inventory_completeness import inventory_completeness_diagnostic

class TestInventoryCompleteness(unittest.TestCase):
    def test_short_page_is_not_proof(self):
        r=inventory_completeness_diagnostic([],[],500)
        self.assertFalse(r["open_orders_completeness_verified"])
    def test_page_limit_flag(self):
        r=inventory_completeness_diagnostic([], [{"id":"a","symbol":"A"}],1)
        self.assertTrue(r["open_orders_at_page_limit"])
    def test_duplicate_ids(self):
        r=inventory_completeness_diagnostic([], [{"id":"x","symbol":"A"},{"id":"x","symbol":"A"}])
        self.assertEqual(r["open_orders_duplicate_ids_count"],1)
    def test_missing_ids(self):
        r=inventory_completeness_diagnostic([], [{"symbol":"A"}])
        self.assertEqual(r["open_orders_missing_ids_count"],1)
    def test_missing_symbols(self):
        r=inventory_completeness_diagnostic([], [{"id":"x"}])
        self.assertEqual(r["open_orders_missing_symbols_count"],1)
    def test_bad_limit_rejected(self):
        with self.assertRaises(ValueError):
            inventory_completeness_diagnostic([],[],0)
    def test_bad_inventory_rejected(self):
        with self.assertRaises(ValueError):
            inventory_completeness_diagnostic([],[None])

if __name__=="__main__":
    unittest.main()
