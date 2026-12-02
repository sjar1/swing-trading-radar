import unittest
from swing_options_paper_coverage_matrix import coverage_matrix as check
class CoverageMatrixTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_equity","symbol":"SECRET_SYMBOL_472","qty":"10","side":"long"}]
        self.o=[{"asset_class":"us_equity","symbol":"SECRET_SYMBOL_472","side":"sell","type":"stop","status":"new","qty":"10","filled_qty":"0","order_class":"simple"}]
    def audit(self):return check(self.p,self.o)
    def test_stop_candidate(self):
        self.assertEqual(self.audit()["coverage_positions_with_stop_candidate_count"],1)
    def test_not_verified(self):
        self.assertFalse(self.audit()["protective_coverage_verified"])
    def test_missing_stop(self):
        self.o=[];self.assertEqual(self.audit()["coverage_positions_without_stop_candidate_count"],1)
    def test_profit_exit(self):
        self.o[0]["type"]="limit";self.assertEqual(self.audit()["coverage_positions_with_profit_exit_candidate_count"],1)
    def test_overlap(self):
        self.o.append({**self.o[0],"type":"limit"})
        self.assertEqual(self.audit()["coverage_positions_with_overlapping_exit_quantity_count"],1)
    def test_partial_stop(self):
        self.o[0]["qty"]="5";self.assertEqual(self.audit()["coverage_positions_with_insufficient_stop_quantity_count"],1)
    def test_filled_quantity(self):
        self.o[0]["filled_qty"]="3";self.assertEqual(self.audit()["coverage_positions_with_insufficient_stop_quantity_count"],1)
    def test_linked(self):
        self.o[0]["order_class"]="oco";self.assertEqual(self.audit()["coverage_positions_with_unresolved_linkage_count"],1)
    def test_short(self):
        self.p[0]["side"]="short";self.o[0]["side"]="buy";self.assertEqual(self.audit()["coverage_positions_with_stop_candidate_count"],1)
    def test_wrong_side(self):
        self.o[0]["side"]="buy";self.assertEqual(self.audit()["coverage_positions_without_stop_candidate_count"],1)
    def test_bad_quantity(self):
        self.o[0]["qty"]="bad";self.assertEqual(self.audit()["coverage_positions_with_ambiguous_order_quantity_count"],1)
    def test_duplicate_position(self):
        self.p.append(dict(self.p[0]));self.assertIn("position_identity_or_quantity_ambiguous",self.audit()["coverage_matrix_blockers"])
    def test_orphan_sell(self):
        self.p=[];self.assertEqual(self.audit()["coverage_orphan_exit_candidates_count"],1)
    def test_privacy(self):
        self.o[0]["id"]="SECRET_ORDER_ID_472"
        r=str(self.audit());self.assertNotIn("SECRET_SYMBOL_472",r);self.assertNotIn("SECRET_ORDER_ID_472",r)
    def test_invalid(self):
        self.assertFalse(check(None,[])["coverage_matrix_verified"])
    def test_empty(self):
        self.p=[];self.o=[];self.assertFalse(self.audit()["coverage_matrix_verified"])
if __name__=="__main__":unittest.main()
