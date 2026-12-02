import unittest
from swing_options_paper_lifecycle import inspect_options_lifecycle as inspect

class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.p=[{"asset_class":"us_option","symbol":"SPYOPT","qty":"2"}]
        self.o=[{"asset_class":"us_option","id":"order-1","symbol":"SPYOPT",
                 "qty":"2","filled_qty":"0","side":"sell","status":"new"}]
    def audit(self, **kwargs):
        return inspect(self.p,self.o,snapshot_complete=True,recovery_confirmed=True,**kwargs)
    def test_valid_reconciliation_never_enables_orders(self):
        r=self.audit()
        self.assertTrue(r["lifecycle_verified"])
        self.assertFalse(r["orders_enabled"])
        self.assertFalse(r["execution_ready"])
    def test_kill_switch(self):
        self.assertIn("kill_switch_not_confirmed_off",self.audit(kill_switch_off=False)["blockers"])
    def test_missing_snapshot(self):
        self.assertFalse(inspect(self.p,self.o,recovery_confirmed=True)["lifecycle_verified"])
    def test_missing_recovery(self):
        self.assertFalse(inspect(self.p,self.o,snapshot_complete=True)["lifecycle_verified"])
    def test_invalid_inventory(self):
        self.assertFalse(inspect(None,self.o)["lifecycle_verified"])
    def test_missing_id(self):
        self.o[0].pop("id")
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_duplicate_id(self):
        self.o.append(dict(self.o[0]))
        self.assertIn("missing_or_duplicate_order_id",self.audit()["blockers"])
    def test_unknown_status(self):
        self.o[0]["status"]="mystery"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_invalid_quantity(self):
        self.o[0]["qty"]="NaN"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_overfill(self):
        self.o[0]["filled_qty"]="3"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_zero_remaining(self):
        self.o[0]["filled_qty"]="2"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_partial_fill_count(self):
        self.o[0]["filled_qty"]="1"
        self.assertEqual(self.audit()["partially_filled_option_order_count"],1)
    def test_pending_cancel(self):
        self.o[0]["status"]="pending_cancel"
        self.assertIn("unsettled_cancel_replace",self.audit()["blockers"])
    def test_pending_replace(self):
        self.o[0]["status"]="pending_replace"
        self.assertIn("unsettled_cancel_replace",self.audit()["blockers"])
    def test_oversell(self):
        self.o[0]["qty"]="3"
        self.assertIn("sell_orders_exceed_visible_long_position",self.audit()["blockers"])
    def test_unmatched_sell(self):
        self.o[0]["symbol"]="OTHER"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_conflicting_orders(self):
        self.o.append({**self.o[0],"id":"order-2","side":"buy"})
        self.assertIn("conflicting_active_orders",self.audit()["blockers"])
    def test_multiple_exit_orders(self):
        self.o.append({**self.o[0],"id":"order-2","qty":"1"})
        self.assertIn("multiple_active_orders_require_linkage_reconciliation",self.audit()["blockers"])
    def test_missing_exit(self):
        self.o=[]
        self.assertIn("option_position_exit_not_reconciled",self.audit()["blockers"])
    def test_invalid_position(self):
        self.p[0]["qty"]="bad"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_duplicate_position(self):
        self.p.append(dict(self.p[0]))
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_unknown_side(self):
        self.o[0]["side"]="hold"
        self.assertFalse(self.audit()["lifecycle_verified"])
    def test_nonoption_ignored(self):
        self.o.append({"asset_class":"us_equity"})
        self.assertTrue(self.audit()["lifecycle_verified"])

if __name__=="__main__":
    unittest.main()
