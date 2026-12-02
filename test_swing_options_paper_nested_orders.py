import unittest
from swing_options_paper_nested_orders import inspect_nested_orders as inspect
class NestedOrderTests(unittest.TestCase):
    def setUp(self):
        self.child={"id":"stop","status":"new","type":"stop","qty":"10","filled_qty":"0","side":"sell","stop_price":"10"}
        self.root={"id":"parent","order_class":"bracket","status":"new","legs":[self.child]}
    def check(self):
        return inspect([self.root])
    def test_child_observed_not_certified(self):
        x=self.check()
        self.assertEqual(x["active_nested_stop_candidate_count"],1)
        self.assertFalse(x["nested_protective_coverage_verified"])
        self.assertFalse(x["orders_enabled"])
    def test_missing_legs(self):
        self.root.pop("legs")
        self.assertIn("linked_root_without_nested_legs",self.check()["blockers"])
    def test_empty_legs(self):
        self.root["legs"]=[]
        self.assertEqual(self.check()["linked_roots_missing_legs"],1)
    def test_malformed_legs(self):
        self.root["legs"]="bad"
        self.assertFalse(self.check()["nested_structure_valid"])
    def test_duplicate_id(self):
        self.child["id"]="parent"
        self.assertIn("missing_or_duplicate_nested_order_id",self.check()["blockers"])
    def test_missing_id(self):
        self.child.pop("id")
        self.assertIn("missing_or_duplicate_nested_order_id",self.check()["blockers"])
    def test_invalid_child(self):
        self.root["legs"]=[None]
        self.assertIn("malformed_nested_child",self.check()["blockers"])
    def test_overfilled_stop(self):
        self.child["filled_qty"]="11"
        self.assertIn("nested_stop_remaining_quantity_unverified",self.check()["blockers"])
    def test_inactive_stop_not_counted(self):
        self.child["status"]="canceled"
        self.assertEqual(self.check()["active_nested_stop_candidate_count"],0)
    def test_unknown_class(self):
        self.root["order_class"]="mystery"
        self.assertIn("unknown_root_order_class",self.check()["blockers"])
    def test_invalid_response(self):
        self.assertFalse(inspect(None)["nested_structure_valid"])
    def test_empty_response_not_protection(self):
        self.assertFalse(inspect([])["nested_protective_coverage_verified"])
    def test_nested_depth(self):
        cur=self.child
        for i in range(9):
            child={"id":str(i),"legs":[]}
            cur["legs"]=[child]
            cur=child
        self.assertIn("nested_depth_exceeded",self.check()["blockers"])
    def test_nested_leg_count_limit(self):
        self.root["legs"]=[{"id":str(i)} for i in range(101)]
        self.assertIn("nested_leg_count_exceeded",self.check()["blockers"])
    def test_oco(self):
        self.root["order_class"]="oco"
        self.assertEqual(self.check()["linked_root_order_count"],1)
    def test_oto(self):
        self.root["order_class"]="oto"
        self.assertEqual(self.check()["linked_root_order_count"],1)
if __name__=="__main__":unittest.main()
