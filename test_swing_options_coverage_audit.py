import unittest
from datetime import datetime, timedelta, timezone
from swing_options_coverage_audit import summarize_coverage, select_candidates, MAX_SAMPLES

class TestCoverageAudit(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
        self.symbol = "SPY270115C00600000"
        self.contract = {"symbol": self.symbol, "open_interest": 200}
        self.snapshot = {"latestQuote": {"bp": 1.0, "ap": 1.05,
            "t": (self.now - timedelta(seconds=10)).isoformat()}, "dailyBar": {"v": 30}}

    def test_valid_sample(self):
        r = summarize_coverage([self.contract], {self.symbol: self.snapshot}, self.now)
        self.assertEqual(r["eligible_for_further_review"], 1)
        self.assertEqual(r["contract_open_interest_field_present"], 1)

    def test_missing_oi_fails_closed(self):
        c = {"symbol": self.symbol}
        r = summarize_coverage([c], {self.symbol: self.snapshot}, self.now)
        self.assertEqual(r["eligible_for_further_review"], 0)
        self.assertEqual(r["rejection_reasons"]["open_interest_unverified_or_low"], 1)

    def test_stale_quote_fails_closed(self):
        self.snapshot["latestQuote"]["t"] = (self.now - timedelta(minutes=5)).isoformat()
        r = summarize_coverage([self.contract], {self.symbol: self.snapshot}, self.now)
        self.assertEqual(r["rejection_reasons"]["stale_quote"], 1)

    def test_missing_snapshot(self):
        r = summarize_coverage([self.contract], {}, self.now)
        self.assertEqual(r["snapshot_returned"], 0)
        self.assertEqual(r["eligible_for_further_review"], 0)

    def test_selection_prefers_oi_qualified_numeric_strings(self):
        items = [
            {"symbol": "A", "status": "active", "open_interest": "20"},
            {"symbol": "B", "status": "active", "open_interest": "100"},
            {"symbol": "C", "status": "active", "open_interest": None},
            {"symbol": "D", "status": "active", "open_interest": 250},
        ]
        active, selected = select_candidates(items)
        self.assertEqual(len(active), 4)
        self.assertEqual([x["symbol"] for x in selected], ["B", "D"])

    def test_selection_caps_at_twenty(self):
        items = [{"symbol": "S" + str(i), "status": "active", "open_interest": "200"}
                 for i in range(30)]
        _, selected = select_candidates(items)
        self.assertEqual(len(selected), MAX_SAMPLES)

    def test_selection_rejects_bad_payload(self):
        with self.assertRaises(ValueError):
            select_candidates({})

    def test_malformed_payload(self):
        with self.assertRaises(ValueError):
            summarize_coverage([], None, self.now)

if __name__ == "__main__":
    unittest.main()
