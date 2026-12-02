"""Offline regression tests for GET-only options liquidity sample."""
import unittest
from datetime import datetime, timedelta, timezone
from swing_options_liquidity_probe import inspect_sample


class TestLiquidityProbe(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
        self.contract = {"open_interest": 500}
        self.snapshot = {"latestQuote": {"bp": 0.49, "ap": 0.51,
            "t": (self.now-timedelta(seconds=30)).isoformat()},
            "dailyBar": {"v": 50}}

    def test_valid_sample(self):
        self.assertTrue(inspect_sample(self.contract, self.snapshot, self.now)["eligible_for_further_review"])

    def test_stale_quote(self):
        self.snapshot["latestQuote"]["t"] = (self.now-timedelta(minutes=5)).isoformat()
        self.assertIn("stale_quote", inspect_sample(self.contract, self.snapshot, self.now)["reasons"])

    def test_wide_spread(self):
        self.snapshot["latestQuote"]["bp"] = 0.2
        self.assertIn("wide_bid_ask", inspect_sample(self.contract, self.snapshot, self.now)["reasons"])

    def test_missing_liquidity_fails_closed(self):
        result = inspect_sample({}, {"latestQuote": self.snapshot["latestQuote"]}, self.now)
        self.assertFalse(result["eligible_for_further_review"])
        self.assertIn("open_interest_unverified_or_low", result["reasons"])
        self.assertIn("volume_unverified_or_low", result["reasons"])

    def test_numeric_string_open_interest_passes(self):
        self.contract["open_interest"] = "500"
        result = inspect_sample(self.contract, self.snapshot, self.now)
        self.assertTrue(result["eligible_for_further_review"])
        self.assertTrue(result["open_interest_verified"])

    def test_low_numeric_string_open_interest_fails(self):
        self.contract["open_interest"] = "99"
        result = inspect_sample(self.contract, self.snapshot, self.now)
        self.assertIn("open_interest_unverified_or_low", result["reasons"])

    def test_null_or_malformed_open_interest_fails(self):
        for value in (None, True, "-1", " 500", "NaN"):
            self.contract["open_interest"] = value
            self.assertIn("open_interest_unverified_or_low",
                          inspect_sample(self.contract, self.snapshot, self.now)["reasons"])

    def test_missing_quote(self):
        self.assertIn("missing_quote", inspect_sample(self.contract, {}, self.now)["reasons"])


if __name__ == "__main__":
    unittest.main()
