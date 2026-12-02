import unittest
from swing_options_paper_portfolio_reconciliation import reconcile_portfolio as audit, summarize_reconciliation

class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.account={"equity":"10000"}
        self.positions=[]
        self.orders=[]
    def check(self,**kwargs):
        return audit(self.account,self.positions,self.orders,**kwargs)
    def test_summary_does_not_mutate_input_blockers(self):
        source={"risk_reconciled":True,"blockers":[],"orders_enabled":True,"execution_ready":False}
        first=summarize_reconciliation(source)
        second=summarize_reconciliation(source)
        self.assertEqual(source["blockers"],[])
        self.assertEqual(first,second)
        self.assertIn("execution_safety_invariant_failed",first["blockers"])
    def test_summary_rejects_blank_blocker_code(self):
        source={"risk_reconciled":False,"blockers":[""],"orders_enabled":False,"execution_ready":False}
        self.assertIn("invalid_blocker_evidence",summarize_reconciliation(source)["blockers"])
    def test_summary_default_blocked(self):
        report=summarize_reconciliation(self.check())
        self.assertEqual(report["status"],"BLOCKED")
        self.assertFalse(report["execution_ready"])
    def test_summary_verified_still_no_execution(self):
        result=self.check(inventory_complete=True,nested_orders_verified=True,price_units_verified=True,exit_protection_verified=True)
        report=summarize_reconciliation(result)
        self.assertEqual(report["status"],"EVIDENCE_COMPLETE_NOT_AUTHORIZED")
        self.assertFalse(report["orders_enabled"])
    def test_summary_invalid_input(self):
        self.assertEqual(summarize_reconciliation(None)["status"],"BLOCKED")
    def test_summary_missing_blockers_fail_closed(self):
        self.assertIn("risk_not_reconciled",summarize_reconciliation({"risk_reconciled":False,"blockers":[],"orders_enabled":False,"execution_ready":False})["blockers"])
    def test_summary_rejects_execution_enabled(self):
        result={"risk_reconciled":True,"blockers":[],"orders_enabled":True,"execution_ready":False}
        self.assertIn("execution_safety_invariant_failed",summarize_reconciliation(result)["blockers"])
    def test_defaults_fail_closed(self):
        self.assertFalse(self.check()["risk_reconciled"])
    def test_empty_verified_snapshot(self):
        r=self.check(inventory_complete=True,nested_orders_verified=True,price_units_verified=True,exit_protection_verified=True)
        self.assertTrue(r["risk_reconciled"])
        self.assertFalse(r["orders_enabled"])
        self.assertFalse(r["execution_ready"])
    def test_option_cost(self):
        self.positions=[{"symbol":"SPYOPT","asset_class":"us_option","qty":"2","avg_entry_price":"1.25","multiplier":100}]
        self.assertEqual(self.check()["long_option_entry_premium_estimate"],"250.00")
    def test_option_short(self):
        self.positions=[{"symbol":"SPYOPT","asset_class":"us_option","qty":"-1"}]
        self.assertIn("short_option_position_requires_defined_risk",self.check()["blockers"])
    def test_missing_multiplier(self):
        self.positions=[{"symbol":"SPYOPT","asset_class":"us_option","qty":"1","avg_entry_price":"1.00"}]
        self.assertIn("option_position_cost_or_multiplier_unverified",self.check()["blockers"])
    def test_option_reservation(self):
        self.orders=[{"id":"1","symbol":"SPYOPT","asset_class":"us_option","status":"new","side":"buy","qty":"2","filled_qty":"1","type":"limit","limit_price":"0.5"}]
        self.assertEqual(self.check()["pending_option_buy_limit_reservation"],"50.0")
    def test_stock_reservation(self):
        self.orders=[{"id":"1","symbol":"F","asset_class":"us_equity","status":"new","side":"buy","qty":"10","filled_qty":"0","type":"limit","limit_price":"12"}]
        self.assertEqual(self.check()["pending_stock_buy_limit_reservation"],"120")
    def test_market_buy_unpriced(self):
        self.orders=[{"id":"1","asset_class":"us_equity","status":"new","side":"buy","qty":"1","filled_qty":"0","type":"market"}]
        self.assertIn("pending_buy_order_cost_unverified",self.check()["blockers"])
    def test_duplicate_order(self):
        x={"id":"1","asset_class":"us_equity","status":"new","side":"sell","qty":"1","filled_qty":"0"}
        self.orders=[x,dict(x)]
        self.assertIn("duplicate_or_missing_active_order_id",self.check()["blockers"])
    def test_pending_replace(self):
        self.orders=[{"id":"1","asset_class":"us_equity","status":"pending_replace","side":"sell","qty":"1","filled_qty":"0"}]
        self.assertIn("unsettled_cancel_replace",self.check()["blockers"])
    def test_allocation_cap(self):
        self.positions=[{"symbol":"SPYOPT","asset_class":"us_option","qty":"2","avg_entry_price":"6","multiplier":100}]
        self.assertIn("options_allocation_above_ten_percent",self.check()["blockers"])
    def test_unknown_class(self):
        self.positions=[{"symbol":"X","asset_class":"crypto","qty":"1"}]
        self.assertFalse(self.check()["risk_reconciled"])
    def test_bad_equity(self):
        self.account["equity"]="NaN"
        self.assertIn("equity_unverified",self.check()["blockers"])
    def test_missing_inventory(self):
        self.assertIn("invalid_broker_inventory",audit(self.account,None,[])["blockers"])
    def test_duplicate_position(self):
        p={"symbol":"F","asset_class":"us_equity","qty":"1"}
        self.positions=[p,dict(p)]
        self.assertIn("invalid_or_duplicate_position",self.check()["blockers"])
    def test_missing_exit_evidence(self):
        self.assertIn("protective_exit_unverified",self.check()["blockers"])
    def test_unknown_order_status(self):
        self.orders=[{"status":"mystery"}]
        self.assertIn("unknown_order_status",self.check()["blockers"])
    def test_overfilled_active_order(self):
        self.orders=[{"id":"1","status":"new","asset_class":"us_option","side":"buy","qty":"1","filled_qty":"2"}]
        self.assertIn("active_order_quantity_or_type_unverified",self.check()["blockers"])

if __name__=="__main__":unittest.main()
