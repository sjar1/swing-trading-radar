import unittest
from datetime import datetime,timezone
from swing_options_paper_preflight import assess_paper_option_intent as check

class TestPaperPreflight(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,tzinfo=timezone.utc)
        self.i={"asset_class":"us_option","side":"buy","position_intent":"buy_to_open","type":"limit","environment":"paper","qty":1,"limit_price":"0.30","multiplier":100,"expiration_date":"2027-01-15","option_type":"call","symbol":"SPY270115C00600000","quote_fresh_verified":True,"contract_verified":True,"exit_plan_verified":True}
        self.a={"equity":"10000"}
        self.v={"complete":True,"risk_verified":True,"options_premium_exposure":"0","pending_options_premium":"0","combined_risk":"0"}
    def run_check(self):
        return check(self.i,self.a,self.v,self.now)
    def test_valid_hypothetical_never_enables_orders(self):
        r=self.run_check()
        self.assertTrue(r["preflight_eligible"])
        self.assertFalse(r["orders_enabled"])
        self.assertFalse(r["execution_ready"])
    def test_disabled_kill_switch_required(self):
        self.assertIn("paper_options_kill_switch_not_off",check(self.i,self.a,self.v,self.now,enabled=True)["blockers"])
    def test_not_option(self):
        self.i["asset_class"]="us_equity"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_sell_rejected(self):
        self.i["side"]="sell"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_sell_to_open_rejected(self):
        self.i["position_intent"]="sell_to_open"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_market_order_rejected(self):
        self.i["type"]="market"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_live_rejected(self):
        self.i["environment"]="live"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_fractional_qty_rejected(self):
        self.i["qty"]="0.5"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_negative_qty_rejected(self):
        self.i["qty"]=-1
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_invalid_limit_rejected(self):
        self.i["limit_price"]="NaN"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_nonstandard_multiplier_rejected(self):
        self.i["multiplier"]=10
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_bad_equity_rejected(self):
        self.a["equity"]=0
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_bad_expiration_rejected(self):
        self.i["expiration_date"]="invalid"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_short_expiration_rejected(self):
        self.i["expiration_date"]="2026-12-10"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_unknown_option_type(self):
        self.i["option_type"]="other"
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_missing_symbol(self):
        self.i["symbol"]=""
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_stale_quote(self):
        self.i["quote_fresh_verified"]=False
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_unverified_contract(self):
        self.i["contract_verified"]=False
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_unverified_exit(self):
        self.i["exit_plan_verified"]=False
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_incomplete_inventory(self):
        self.v["complete"]=False
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_unverified_risk(self):
        self.v["risk_verified"]=False
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_unverified_exposure(self):
        self.v["pending_options_premium"]=None
        self.assertFalse(self.run_check()["preflight_eligible"])
    def test_trade_cap(self):
        self.i["limit_price"]="1.50"
        self.assertIn("one_percent_trade_cap",self.run_check()["blockers"])
    def test_allocation_cap(self):
        self.v["options_premium_exposure"]="980"
        self.assertIn("ten_percent_options_cap",self.run_check()["blockers"])
    def test_combined_risk_cap(self):
        self.v["combined_risk"]="590"
        self.assertIn("six_percent_combined_risk_cap",self.run_check()["blockers"])
    def test_bad_input_fails_closed(self):
        self.assertFalse(check(None,self.a,self.v,self.now)["preflight_eligible"])
    def test_naive_time_fails_closed(self):
        self.assertFalse(check(self.i,self.a,self.v,datetime(2026,12,2))["preflight_eligible"])
if __name__=="__main__":unittest.main()
