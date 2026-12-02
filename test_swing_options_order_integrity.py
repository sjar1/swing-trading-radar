import unittest
from swing_options_order_integrity import open_order_integrity as audit, stock_order_overlap_diagnostic as overlap

class TestOrderIntegrity(unittest.TestCase):
    def o(self,**kwargs):
        return dict({"id":"a","symbol":"F","asset_class":"us_equity","status":"new","side":"buy","time_in_force":"gtc","type":"limit","limit_price":"10","order_class":"simple"},**kwargs)
    def test_simple_order_no_flags(self):
        r=audit([self.o()])
        self.assertEqual(r["open_orders_unexpected_status_count"],0)
        self.assertFalse(r["open_order_integrity_verified"])
    def test_partially_filled_status(self):
        self.assertEqual(audit([self.o(status="partially_filled")])["open_orders_unexpected_status_count"],0)
    def test_filled_status_unexpected(self):
        self.assertEqual(audit([self.o(status="filled")])["open_orders_unexpected_status_count"],1)
    def test_missing_status(self):
        self.assertEqual(audit([self.o(status=None)])["open_orders_unexpected_status_count"],1)
    def test_unknown_side(self):
        self.assertEqual(audit([self.o(side="short")])["open_orders_invalid_side_count"],1)
    def test_missing_tif(self):
        self.assertEqual(audit([self.o(time_in_force=None)])["open_orders_unknown_time_in_force_count"],1)
    def test_unknown_tif(self):
        self.assertEqual(audit([self.o(time_in_force="never")])["open_orders_unknown_time_in_force_count"],1)
    def test_bad_limit(self):
        self.assertEqual(audit([self.o(limit_price="NaN")])["open_orders_invalid_limit_price_count"],1)
    def test_zero_limit(self):
        self.assertEqual(audit([self.o(limit_price="0")])["open_orders_invalid_limit_price_count"],1)
    def test_bad_stop(self):
        self.assertEqual(audit([self.o(type="stop",stop_price="-1")])["open_orders_invalid_stop_price_count"],1)
    def test_stop_limit_both_prices(self):
        r=audit([self.o(type="stop_limit",limit_price=None,stop_price=None)])
        self.assertEqual(r["open_orders_invalid_limit_price_count"],1)
        self.assertEqual(r["open_orders_invalid_stop_price_count"],1)
    def test_grouped_unreconciled(self):
        self.assertEqual(audit([self.o(order_class="bracket")])["open_orders_grouped_or_linked_unreconciled_count"],1)
    def test_nested_unreconciled(self):
        self.assertEqual(audit([self.o(legs=[{"id":"b"}])])["open_orders_grouped_or_linked_unreconciled_count"],1)
    def test_parent_unreconciled(self):
        self.assertEqual(audit([self.o(parent_order_id="parent")])["open_orders_grouped_or_linked_unreconciled_count"],1)
    def test_invalid_orders(self):
        with self.assertRaises(ValueError):audit([None])
    def test_existing_position_buy_overlap(self):
        r=overlap([{"symbol":"F","asset_class":"us_equity"}],[self.o()])
        self.assertEqual(r["stock_buy_orders_overlapping_existing_position_count"],1)
    def test_sell_without_position(self):
        r=overlap([],[self.o(side="sell")])
        self.assertEqual(r["stock_sell_orders_without_visible_position_count"],1)
    def test_sell_with_position(self):
        r=overlap([{"symbol":"F","asset_class":"us_equity"}],[self.o(side="sell")])
        self.assertEqual(r["stock_sell_orders_without_visible_position_count"],0)
    def test_missing_order_symbol(self):
        r=overlap([],[self.o(symbol=None)])
        self.assertEqual(r["stock_orders_missing_symbol_or_side_count"],1)
    def test_options_not_counted_as_stock(self):
        r=overlap([],[self.o(asset_class="us_option",side="sell")])
        self.assertEqual(r["stock_sell_orders_without_visible_position_count"],0)
    def test_empty_not_certified(self):
        self.assertFalse(overlap([],[])["order_position_linkage_verified"])
    def test_invalid_positions(self):
        with self.assertRaises(ValueError):overlap([None],[])
    def test_invalid_order_inventory(self):
        with self.assertRaises(ValueError):overlap([],[None])

if __name__=="__main__":unittest.main()
