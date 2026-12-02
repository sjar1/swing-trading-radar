import unittest
from datetime import datetime,timezone,timedelta
from swing_options_planning_audit import assess_premium_budget

class TestAuditClockRegression(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
        self.snapshot={"latestQuote":{"ap":"0.25"}}
    def c(self,days):
        return {"type":"call","expiration_date":(self.now+timedelta(days=days)).date().isoformat()}
    def test_30_day_boundary(self):
        self.assertEqual(assess_premium_budget(self.c(30),self.snapshot,"10000",self.now),"hypothetical_premium_within_standalone_caps")
    def test_60_day_boundary(self):
        self.assertEqual(assess_premium_budget(self.c(60),self.snapshot,"10000",self.now),"hypothetical_premium_within_standalone_caps")
    def test_29_day_rejection(self):
        self.assertEqual(assess_premium_budget(self.c(29),self.snapshot,"10000",self.now),"expiry_outside_30_to_60_dte")
    def test_61_day_rejection(self):
        self.assertEqual(assess_premium_budget(self.c(61),self.snapshot,"10000",self.now),"expiry_outside_30_to_60_dte")
    def test_naive_audit_clock_rejected(self):
        self.assertEqual(assess_premium_budget(self.c(45),self.snapshot,"10000",datetime(2026,12,2)),"invalid_audit_time")
    def test_invalid_audit_clock_rejected(self):
        self.assertEqual(assess_premium_budget(self.c(45),self.snapshot,"10000","2026-12-02"),"invalid_audit_time")

if __name__=="__main__":unittest.main()
