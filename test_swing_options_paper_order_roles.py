import unittest
from swing_options_paper_order_roles import classify_stock_orders as classify
class OrderRoleTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_equity","symbol":"F","qty":"10"}]
        self.o=[{"asset_class":"us_equity","symbol":"F","status":"new","side":"sell","type":"stop","qty":"10","filled_qty":"0","order_class":"simple"}]
    def check(self):return classify(self.p,self.o)
    def test_stop_candidate_not_proven(self):
        r=self.check();self.assertEqual(r["stock_orders_protective_stop_candidate_count"],1);self.assertFalse(r["protective_coverage_verified"])
    def test_profit_exit_candidate(self):
        self.o[0]["type"]="limit";self.assertEqual(self.check()["stock_orders_profit_exit_candidate_count"],1)
    def test_buy_entry(self):
        self.o[0]["side"]="buy";self.assertEqual(self.check()["stock_orders_entry_candidate_count"],1)
    def test_no_position_buy_entry(self):
        self.p=[];self.o[0]["side"]="buy";self.assertEqual(self.check()["stock_orders_entry_candidate_count"],1)
    def test_no_position_sell_ambiguous(self):
        self.p=[];self.assertEqual(self.check()["stock_orders_ambiguous_count"],1)
    def test_short_stop(self):
        self.p[0]["qty"]="-10";self.o[0]["side"]="buy";self.assertEqual(self.check()["stock_orders_protective_stop_candidate_count"],1)
    def test_short_sell_add(self):
        self.p[0]["qty"]="-10";self.assertEqual(self.check()["stock_orders_entry_candidate_count"],1)
    def test_linked_unverified(self):
        self.o[0]["order_class"]="oco";self.assertIn("linked_order_role_unverified",self.check()["blockers"])
    def test_partial_fill(self):
        self.o[0]["filled_qty"]="5";self.assertEqual(self.check()["stock_orders_protective_stop_candidate_count"],1)
    def test_fully_filled_invalid(self):
        self.o[0]["filled_qty"]="10";self.assertEqual(self.check()["stock_orders_ambiguous_count"],1)
    def test_invalid_status(self):
        self.o[0]["status"]="canceled";self.assertEqual(self.check()["stock_orders_ambiguous_count"],1)
    def test_option_not_stock(self):
        self.o[0]["asset_class"]="us_option";self.assertEqual(self.check()["stock_orders_non_stock_count"],1)
    def test_invalid_inventory(self):
        self.assertFalse(classify(None,[])["order_roles_verified"])
    def test_no_sensitive_identifiers(self):
        self.p[0]["symbol"] = "SECRET_STOCK_SYMBOL_927"
        self.o[0]["symbol"] = "SECRET_STOCK_SYMBOL_927"
        self.o[0]["id"] = "SECRET_ORDER_ID_927"
        result = self.check()
        self.assertNotIn("SECRET_STOCK_SYMBOL_927", str(result))
        self.assertNotIn("SECRET_ORDER_ID_927", str(result))
    def test_market_exit(self):
        self.o[0]["type"]="market";self.assertEqual(self.check()["stock_orders_other_exit_candidate_count"],1)
    def test_empty(self):
        self.o=[];self.assertFalse(self.check()["order_roles_verified"])
if __name__=="__main__":unittest.main()
