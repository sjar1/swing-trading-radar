import unittest
from datetime import datetime, timezone, timedelta
from swing_options_paper_dry_run import evaluate_dry_run

class TestDryRun(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,tzinfo=timezone.utc)
        self.intent={"asset_class":"us_option","side":"buy","position_intent":"buy_to_open",
                     "type":"limit","environment":"paper","qty":1,"limit_price":"0.30",
                     "multiplier":100,"expiration_date":"2027-01-15","option_type":"call",
                     "symbol":"SPY270115C00600000","quote_fresh_verified":True,
                     "contract_verified":True,"exit_plan_verified":True}
        self.account={"equity":"10000"}
        self.inventory={"complete":True,"risk_verified":True,"options_premium_exposure":"0",
                        "pending_options_premium":"0","combined_risk":"0"}
        self.controls={"environment":"paper","options_orders_enabled":False,
                       "stock_orders_unchanged":True,"paper_options_approval_verified":True,
                       "market_session_verified":True,"exit_automation_verified":True,
                       "idempotency_verified":True,"daily_order_cap_verified":True,
                       "buying_power_verified":True,"quote_feed_entitlement_verified":True,
                       "approval_for_execution":False,"snapshot_time":self.now,
                       "inventory_complete":True,"restart_recovery_verified":True}
    def check(self):
        return evaluate_dry_run(self.intent,self.account,self.inventory,[],[],self.now,self.controls)
    def test_hypothetical_pass_never_submits(self):
        r=self.check()
        self.assertTrue(r["dry_run_eligible"])
        self.assertFalse(r["orders_enabled"])
        self.assertFalse(r["execution_ready"])
    def test_broker_approval(self):
        self.controls["paper_options_approval_verified"]=False
        self.assertIn("options_broker_approval_unverified",self.check()["blockers"])
    def test_live_environment(self):
        self.controls["environment"]="live"
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_kill_switch(self):
        self.controls["options_orders_enabled"]=True
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_stock_isolation(self):
        self.controls["stock_orders_unchanged"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_exit_automation(self):
        self.controls["exit_automation_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_market_session(self):
        self.controls["market_session_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_idempotency(self):
        self.controls["idempotency_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_daily_cap(self):
        self.controls["daily_order_cap_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_buying_power(self):
        self.controls["buying_power_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_quote_entitlement(self):
        self.controls["quote_feed_entitlement_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_authorization_off(self):
        self.controls["approval_for_execution"]=True
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_stale_snapshot(self):
        self.controls["snapshot_time"]=self.now-timedelta(minutes=3)
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_future_snapshot(self):
        self.controls["snapshot_time"]=self.now+timedelta(seconds=1)
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_naive_snapshot(self):
        self.controls["snapshot_time"]=datetime(2026,12,2)
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_inventory(self):
        self.controls["inventory_complete"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_restart(self):
        self.controls["restart_recovery_verified"]=False
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_preflight_risk(self):
        self.intent["limit_price"]="2.00"
        self.assertFalse(self.check()["dry_run_eligible"])
    def test_active_order_conflict(self):
        orders=[{"asset_class":"us_option","id":"x","symbol":"SPYOPT",
                 "qty":"1","filled_qty":"0","side":"sell","status":"new"}]
        r=evaluate_dry_run(self.intent,self.account,self.inventory,[],orders,self.now,self.controls)
        self.assertFalse(r["dry_run_eligible"])
    def test_missing_controls(self):
        r=evaluate_dry_run(self.intent,self.account,self.inventory,[],[],self.now,None)
        self.assertFalse(r["dry_run_eligible"])
    def test_missing_time(self):
        r=evaluate_dry_run(self.intent,self.account,self.inventory,[],[],None,self.controls)
        self.assertFalse(r["dry_run_eligible"])

if __name__=="__main__":
    unittest.main()
