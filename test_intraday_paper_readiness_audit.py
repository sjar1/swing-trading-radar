import unittest
from datetime import datetime, timezone
from intraday_paper_readiness_audit import audit


class ReadinessAuditTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        self.config = {"BASE": "https://paper-api.alpaca.markets",
                       "NEW_ENTRY_REWARD_RISK": 3.0, "MAX_OPEN_POSITIONS": 10,
                       "MAX_TRADE_RISK": 0.01, "MAX_TOTAL_OPEN_RISK": 0.06}
        self.paper = {"mode": "ALPACA_PAPER_ONLY",
                      "generated_at": self.now.isoformat(), "execution_diagnostics": {}}
        self.signals = {"generated_at": self.now.isoformat()}

    def test_clean_offline_data_still_never_certifies_broker(self):
        result = audit(self.config, self.paper, self.signals, now=self.now)
        self.assertFalse(result["execution_ready"])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertEqual(result["status"], "REVIEW_REQUIRED")

    def test_wrong_reward_risk_detected(self):
        self.config["NEW_ENTRY_REWARD_RISK"] = 2.0
        result = audit(self.config, self.paper, self.signals, now=self.now)
        row = next(f for f in result["findings"] if f["check"] == "reward_risk_3_to_1")
        self.assertFalse(row["passed"])

    def test_stale_snapshots_detected(self):
        self.paper["generated_at"] = "2026-12-02T20:30:54+00:00"
        result = audit(self.config, self.paper, self.signals, now=self.now)
        row = next(f for f in result["findings"] if f["check"] == "paper_fresh_30m")
        self.assertFalse(row["passed"])

    def test_live_endpoint_detected(self):
        self.config["BASE"] = "https://api.alpaca.markets"
        result = audit(self.config, self.paper, self.signals, now=self.now)
        self.assertFalse(next(f for f in result["findings"] if f["check"] == "paper_only_endpoint")["passed"])


if __name__ == "__main__":
    unittest.main()
