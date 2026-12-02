"""Offline contract-screening regression tests. No broker access."""
import unittest
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from swing_options_planner import OptionsProposal
from swing_options_screen import OptionLegQuote, assess_contract, assess_long_option


class TestContractScreen(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 2, 15, 0, tzinfo=timezone.utc)
        self.expiry = date(2027, 1, 15)

    def quote(self, **updates):
        values = dict(symbol="F", expiry=self.expiry, right="call",
                      strike=Decimal("12"), bid=Decimal("0.49"),
                      ask=Decimal("0.51"), open_interest=500, volume=100,
                      observed_at=self.now - timedelta(seconds=30))
        values.update(updates)
        return OptionLegQuote(**values)

    def proposal(self, **updates):
        values = dict(strategy="long_call", underlying="F", expiry=self.expiry,
                      contracts=1, net_debit_per_share=Decimal("0.51"))
        values.update(updates)
        return OptionsProposal(**values)

    def test_good_quote_passes(self):
        result = assess_long_option(self.proposal(), self.quote(), 7500, self.now)
        self.assertTrue(result["eligible_for_further_review"])
        self.assertFalse(result["order_submission_enabled"])

    def test_stale_quote_fails(self):
        result = assess_contract(self.quote(observed_at=self.now-timedelta(minutes=5)), self.now)
        self.assertIn("stale_or_future_quote", result["reasons"])

    def test_wide_spread_fails(self):
        result = assess_contract(self.quote(bid=Decimal("0.20")), self.now)
        self.assertIn("wide_bid_ask_spread", result["reasons"])

    def test_illiquid_fails(self):
        result = assess_contract(self.quote(open_interest=1, volume=0), self.now)
        self.assertIn("low_open_interest", result["reasons"])
        self.assertIn("low_volume", result["reasons"])

    def test_cost_below_ask_fails(self):
        result = assess_long_option(self.proposal(net_debit_per_share=Decimal("0.50")), self.quote(), 7500, self.now)
        self.assertIn("proposed_debit_below_ask", result["reasons"])

    def test_spread_not_supported_by_screener(self):
        with self.assertRaises(ValueError):
            assess_long_option(self.proposal(strategy="bull_call_debit_spread"), self.quote(), 7500, self.now)

    def test_quote_mismatch_fails(self):
        with self.assertRaises(ValueError):
            assess_long_option(self.proposal(), self.quote(symbol="RIOT"), 7500, self.now)


if __name__ == "__main__":
    unittest.main()
