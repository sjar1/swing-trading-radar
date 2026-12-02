import unittest
from swing_options_paper_individual_orders import inspect_individual_linked_orders as inspect
PAPER="https://paper-api.alpaca.markets"
ID="aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa"
class IndividualOrdersTests(unittest.TestCase):
    def setUp(self):
        self.order={"id":ID,"order_class":"bracket","symbol":"F","side":"buy"}
        self.detail={**self.order,"legs":[{"id":"bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb","status":"new","type":"stop","qty":"1","filled_qty":"0"}]}
        self.paths=[]
    def fetch(self,url):
        self.paths.append(url)
        return self.detail
    def check(self):
        return inspect(self.fetch,PAPER,[self.order])
    def test_get_nested(self):
        r=self.check()
        self.assertEqual(r["individual_order_lookup_completed_count"],1)
        self.assertEqual(r["individual_order_nested_stop_candidates"],1)
        self.assertIn("nested=true",self.paths[0])
        self.assertFalse(r["individual_order_protection_verified"])
    def test_no_linked_orders(self):
        self.assertEqual(inspect(self.fetch,PAPER,[])["individual_order_lookup_candidate_count"],0)
    def test_invalid_id(self):
        self.order["id"]="unsafe/path"
        self.assertIn("linked_order_id_not_valid_uuid",self.check()["individual_order_lookup_blockers"])
        self.assertEqual(self.paths,[])
    def test_mismatched_id(self):
        self.detail["id"]="cccccccc-cccc-4ccc-cccc-cccccccccccc"
        self.assertIn("individual_order_response_mismatch",self.check()["individual_order_lookup_blockers"])
    def test_mismatched_symbol(self):
        self.detail["symbol"]="X"
        self.assertIn("individual_order_identity_fields_mismatch",self.check()["individual_order_lookup_blockers"])
    def test_mismatched_side(self):
        self.detail["side"]="sell"
        self.assertIn("individual_order_identity_fields_mismatch",self.check()["individual_order_lookup_blockers"])
    def test_missing_legs(self):
        self.detail.pop("legs")
        self.assertIn("linked_detail_missing_nested_legs",self.check()["individual_order_lookup_blockers"])
    def test_failed_get(self):
        def fail(_):raise RuntimeError("unavailable")
        self.assertIn("individual_order_get_unavailable",inspect(fail,PAPER,[self.order])["individual_order_lookup_blockers"])
    def test_invalid_inventory(self):
        self.assertFalse(inspect(self.fetch,PAPER,None)["individual_order_lookup_verified"])
    def test_bounded_requests(self):
        orders=[{**self.order,"id":f"{i:08x}-aaaa-4aaa-aaaa-aaaaaaaaaaaa"} for i in range(11)]
        r=inspect(self.fetch,PAPER,orders)
        self.assertEqual(len(self.paths),10)
        self.assertIn("linked_order_lookup_limit_exceeded",r["individual_order_lookup_blockers"])
    def test_no_ids_in_report(self):
        self.assertNotIn(ID,str(self.check()))
    def test_nonlinked_ignored(self):
        r=inspect(self.fetch,PAPER,[{"id":ID,"order_class":"simple"}])
        self.assertEqual(r["individual_order_lookup_candidate_count"],0)
        self.assertEqual(self.paths,[])
if __name__=="__main__":unittest.main()
