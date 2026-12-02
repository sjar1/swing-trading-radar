import unittest
from swing_options_order_structure import order_structure_diagnostic

class TestOrderStructure(unittest.TestCase):
    def test_empty_still_unverified(self):
        self.assertFalse(order_structure_diagnostic([])["order_linkage_verified"])
    def test_grouped_order_count(self):
        r=order_structure_diagnostic([{"order_class":"bracket"},{"order_class":"oco"}])
        self.assertEqual(r["open_grouped_order_count"],2)
    def test_nested_legs_count(self):
        r=order_structure_diagnostic([{"order_class":"bracket","legs":[{"id":"child"}]}])
        self.assertEqual(r["open_orders_with_nested_legs_count"],1)
        self.assertFalse(r["nested_order_legs_fully_reconciled"])
    def test_unknown_class(self):
        self.assertEqual(order_structure_diagnostic([{"order_class":"unknown"}])["open_orders_unknown_structure_count"],1)
    def test_invalid_legs(self):
        self.assertEqual(order_structure_diagnostic([{"legs":"invalid"}])["open_orders_unknown_structure_count"],1)
    def test_duplicate_ids(self):
        self.assertEqual(order_structure_diagnostic([{"id":"x"},{"id":"x"}])["duplicate_open_order_id_count"],1)
    def test_missing_ids_not_false_duplicates(self):
        self.assertEqual(order_structure_diagnostic([{},{}])["duplicate_open_order_id_count"],0)
    def test_invalid_order_fails_closed(self):
        with self.assertRaises(ValueError):
            order_structure_diagnostic([None])

if __name__=="__main__":
    unittest.main()
