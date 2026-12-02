import unittest
from swing_options_paper_exit_integrity import inspect_exit_integrity as check
class ExitIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_equity","symbol":"SECRET_SYMBOL_947","side":"long","qty":"10"}]
        self.o=[{"asset_class":"us_equity","symbol":"SECRET_SYMBOL_947","side":"sell","status":"new","type":"stop","qty":"10","filled_qty":"0","stop_price":"11","order_class":"simple"}]
    def run_audit(self):return check(self.p,self.o)
    def test_stop_not_verified(self):
        r=self.run_audit();self.assertEqual(r["exit_integrity_stop_candidate_unverified_count"],1);self.assertFalse(r["protective_coverage_verified"])
    def test_missing_stop(self):
        self.o=[];self.assertEqual(self.run_audit()["exit_integrity_no_stop_candidate_count"],1)
    def test_missing_trigger(self):
        self.o[0].pop("stop_price");self.assertEqual(self.run_audit()["exit_integrity_stop_trigger_missing_or_invalid_count"],1)
    def test_stop_quantity_short(self):
        self.o[0]["qty"]="5";self.assertEqual(self.run_audit()["exit_integrity_stop_quantity_below_position_count"],1)
    def test_stop_quantity_over(self):
        self.o[0]["qty"]="11";self.assertEqual(self.run_audit()["exit_integrity_stop_quantity_above_position_count"],1)
    def test_invalid_remaining(self):
        self.o[0]["filled_qty"]="11";self.assertEqual(self.run_audit()["exit_integrity_stop_quantity_unverified_count"],1)
    def test_linked(self):
        self.o[0]["order_class"]="oco";self.assertEqual(self.run_audit()["exit_integrity_linked_exit_uncertain_count"],1)
    def test_trailing(self):
        self.o[0]["type"]="trailing_stop";self.assertEqual(self.run_audit()["exit_integrity_trailing_stop_dynamic_trigger_count"],1)
    def test_stop_limit(self):
        self.o[0]["type"]="stop_limit";self.assertEqual(self.run_audit()["exit_integrity_stop_limit_gap_risk_count"],1)
    def test_multiple(self):
        self.o.append(dict(self.o[0]));self.assertEqual(self.run_audit()["exit_integrity_multiple_stop_candidates_count"],1)
    def test_overlap(self):
        self.o.append({**self.o[0],"type":"limit"})
        self.assertEqual(self.run_audit()["exit_integrity_exit_quantity_overlap_count"],1)
    def test_short(self):
        self.p[0]["side"]="short";self.o[0]["side"]="buy";self.assertEqual(self.run_audit()["exit_integrity_stop_candidate_unverified_count"],1)
    def test_wrong_side(self):
        self.o[0]["side"]="buy";self.assertEqual(self.run_audit()["exit_integrity_no_stop_candidate_count"],1)
    def test_invalid_position(self):
        self.p[0]["qty"]="nan";self.assertEqual(self.run_audit()["exit_integrity_invalid_position_count"],1)
    def test_no_identifiers(self):
        self.o[0]["id"]="SECRET_ORDER_947";r=str(self.run_audit())
        self.assertNotIn("SECRET_SYMBOL_947",r);self.assertNotIn("SECRET_ORDER_947",r)
    def test_invalid_inventory(self):
        self.assertFalse(check(None,[])["protective_exit_integrity_verified"])
    def test_empty(self):
        self.p=[];self.o=[];self.assertFalse(self.run_audit()["protective_exit_integrity_verified"])
if __name__=="__main__":unittest.main()
