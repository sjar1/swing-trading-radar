import unittest
from swing_options_paper_linked_protection import inspect_linked_protection as audit

class LinkedProtectionTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_equity","symbol":"F","qty":"10"}]
        self.o=[{"asset_class":"us_equity","symbol":"F","id":"1","status":"new","type":"stop","order_class":"simple","side":"sell","qty":"10","filled_qty":"0","stop_price":"11"}]
    def check(self):
        return audit(self.p,self.o)
    def test_matched_quantity_not_certified(self):
        r=self.check()
        self.assertEqual(r["stock_positions_with_matching_simple_stop_quantity"],1)
        self.assertFalse(r["protection_verified"])
        self.assertFalse(r["execution_ready"])
    def test_missing_stop(self):
        self.o=[]
        self.assertEqual(self.check()["stock_positions_without_simple_stop"],1)
    def test_partial_fill(self):
        self.o[0]["filled_qty"]="2"
        self.assertIn("stop_quantity_mismatch",self.check()["blockers"])
    def test_overfilled_stop(self):
        self.o[0]["filled_qty"]="11"
        self.assertIn("stop_remaining_quantity_unverified",self.check()["blockers"])
    def test_missing_stop_price(self):
        self.o[0].pop("stop_price")
        self.assertIn("stop_trigger_price_unverified",self.check()["blockers"])
    def test_wrong_side(self):
        self.o[0]["side"]="buy"
        self.assertIn("stop_side_or_asset_class_mismatch",self.check()["blockers"])
    def test_wrong_asset_class(self):
        self.o[0]["asset_class"]="us_option"
        self.assertIn("stop_side_or_asset_class_mismatch",self.check()["blockers"])
    def test_linked_parent(self):
        self.o[0]["parent_order_id"]="parent"
        self.assertIn("linked_order_requires_broker_reconciliation",self.check()["blockers"])
    def test_bracket_order(self):
        self.o[0]["order_class"]="bracket"
        self.assertEqual(self.check()["linked_order_count"],1)
    def test_nested_legs(self):
        self.o[0]["legs"]=[{"id":"child"}]
        self.assertIn("nested_legs_not_flattened_or_verified",self.check()["blockers"])
    def test_malformed_legs(self):
        self.o[0]["legs"]="invalid"
        self.assertIn("malformed_nested_legs",self.check()["blockers"])
    def test_trailing_stop(self):
        self.o[0]["type"]="trailing_stop"
        self.assertIn("trailing_stop_trigger_not_fixed",self.check()["blockers"])
    def test_multiple_stops(self):
        self.o[0]["qty"]="5"
        self.o.append({**self.o[0],"id":"2"})
        self.assertIn("multiple_simple_stops_require_linkage_review",self.check()["blockers"])
    def test_duplicate_positions(self):
        self.p.append(dict(self.p[0]))
        self.assertIn("duplicate_stock_position",self.check()["blockers"])
    def test_orphan_stop(self):
        self.p=[]
        self.assertIn("stop_without_visible_stock_position",self.check()["blockers"])
    def test_invalid_input(self):
        self.assertIn("invalid_inventory",audit(None,[])["blockers"])
    def test_unknown_order_status(self):
        self.o[0]["status"]="filled"
        self.assertIn("unknown_or_nonactive_order_in_open_snapshot",self.check()["blockers"])
    def test_short_stock_buy_stop(self):
        self.p[0]["qty"]="-10"
        self.o[0]["side"]="buy"
        self.assertEqual(self.check()["stock_positions_with_matching_simple_stop_quantity"],1)

if __name__=="__main__":unittest.main()
