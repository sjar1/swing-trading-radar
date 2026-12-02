import unittest
from swing_options_paper_position_risk import position_risk_evidence as check
class PositionRiskTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_equity","symbol":"F","qty":"10","avg_entry_price":"12"}]
        self.o=[{"asset_class":"us_equity","symbol":"F","qty":"10","filled_qty":"0","status":"new","type":"stop","side":"sell","stop_price":"11","order_class":"simple"}]
    def audit(self):return check(self.p,self.o)
    def test_long_loss(self):
        r=self.audit();self.assertEqual(r["stock_stop_trigger_loss_estimate"],"10");self.assertFalse(r["stock_maximum_loss_certified"])
    def test_short_loss(self):
        self.p[0]["qty"]="-10";self.o[0]["side"]="buy";self.o[0]["stop_price"]="13"
        self.assertEqual(self.audit()["stock_stop_trigger_loss_estimate"],"10")
    def test_profit_side_zero(self):
        self.o[0]["stop_price"]="13";self.assertEqual(self.audit()["stock_stop_trigger_loss_estimate"],"0")
    def test_missing_stop(self):
        self.o=[];self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_linked_stop_rejected(self):
        self.o[0]["order_class"]="oco";self.assertEqual(self.audit()["stock_positions_with_indicative_stop_estimate"],0)
    def test_mismatch_qty(self):
        self.o[0]["qty"]="5";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_partial_fill(self):
        self.o[0]["filled_qty"]="2";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_wrong_side(self):
        self.o[0]["side"]="buy";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_wrong_class(self):
        self.o[0]["asset_class"]="us_option";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_missing_price(self):
        self.o[0].pop("stop_price");self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_trailing_not_fixed(self):
        self.o[0]["type"]="trailing_stop";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_duplicate_stop(self):
        self.o.append(dict(self.o[0]));self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_duplicate_position(self):
        self.p.append(dict(self.p[0]));self.assertIn("invalid_or_duplicate_stock_position",self.audit()["blockers"])
    def test_nan_entry(self):
        self.p[0]["avg_entry_price"]="NaN";self.assertEqual(self.audit()["stock_positions_without_indicative_stop_estimate"],1)
    def test_invalid_inventory(self):
        self.assertFalse(check(None,[])["stock_stop_exposure_estimate_complete"])
    def test_zero_positions(self):
        self.p=[];self.assertFalse(self.audit()["stock_maximum_loss_certified"])
if __name__=="__main__":unittest.main()
