import unittest
from datetime import datetime, timedelta, timezone
from swing_options_planning_audit import assess_premium_budget, summarize_planning

class TestPlanningAudit(unittest.TestCase):
    def setUp(self):
        self.now = datetime.now(timezone.utc)
        self.contract = {"symbol": "SAMPLE", "type": "call", "expiration_date": (self.now + timedelta(days=45)).date().isoformat(), "open_interest": "500"}
        self.snapshot = {"latestQuote": {"bp": 0.45, "ap": 0.50, "t": (self.now - timedelta(seconds=10)).isoformat()}, "dailyBar": {"v": 20}}
    def test_affordable_hypothetical(self):
        self.assertEqual(assess_premium_budget(self.contract, self.snapshot, "10000"), "hypothetical_premium_within_standalone_caps")
    def test_one_percent_cap(self):
        self.assertEqual(assess_premium_budget(self.contract, self.snapshot, "5000"), "one_percent_risk_exceeded")
    def test_invalid_equity(self):
        self.assertEqual(assess_premium_budget(self.contract, self.snapshot, "NaN"), "invalid_equity")
    def test_invalid_type_and_expiry(self):
        c = dict(self.contract, type="other")
        self.assertEqual(assess_premium_budget(c, self.snapshot, "10000"), "unsupported_option_type")
        c = dict(self.contract, expiration_date="invalid")
        self.assertEqual(assess_premium_budget(c, self.snapshot, "10000"), "invalid_expiry")
    def test_summary_never_execution_ready(self):
        r = summarize_planning([self.contract], {"SAMPLE": self.snapshot}, "10000", self.now)
        self.assertEqual(r["liquidity_passed"], 1)
        self.assertEqual(r["standalone_premium_budget_passed"], 1)
        self.assertFalse(r["execution_ready"])
        self.assertFalse(r["portfolio_risk_verified"])
        self.assertFalse(r["orders_enabled"])
    def test_missing_snapshot_fails_closed(self):
        r = summarize_planning([self.contract], {}, "10000", self.now)
        self.assertEqual(r["standalone_premium_budget_passed"], 0)

if __name__ == "__main__":
    unittest.main()
