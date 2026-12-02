"""Offline safety tests for the disabled options proposal planner."""
import unittest
from datetime import date
from decimal import Decimal
from swing_options_planner import OptionsProposal, assess_proposal, OPTIONS_ORDERS_ENABLED


class TestOptionsPlanner(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 2)
        self.expiry = date(2027, 1, 15)  # 44 days

    def proposal(self, **changes):
        values = dict(strategy="long_call", underlying="F", expiry=self.expiry,
                      contracts=1, net_debit_per_share=Decimal("0.50"))
        values.update(changes)
        return OptionsProposal(**values)

    def test_disabled_and_valid_readonly_plan(self):
        self.assertFalse(OPTIONS_ORDERS_ENABLED)
        result = assess_proposal(self.proposal(), 7500, self.today)
        self.assertTrue(result["eligible_for_further_review"])
        self.assertFalse(result["order_submission_enabled"])
        self.assertEqual(result["theoretical_max_loss_excluding_fees"], "50.00")

    def test_ten_percent_options_allocation(self):
        result = assess_proposal(self.proposal(existing_options_committed=Decimal("720")), 7500, self.today)
        self.assertIn("options_10_percent_allocation_exceeded", result["reasons"])

    def test_one_percent_trade_risk(self):
        result = assess_proposal(self.proposal(net_debit_per_share=Decimal("0.80")), 7500, self.today)
        self.assertIn("single_trade_1_percent_risk_exceeded", result["reasons"])

    def test_six_percent_combined_risk(self):
        result = assess_proposal(self.proposal(existing_total_risk_reserved=Decimal("420")), 7500, self.today)
        self.assertIn("aggregate_6_percent_risk_exceeded", result["reasons"])

    def test_expiry_rejected(self):
        result = assess_proposal(self.proposal(expiry=date(2026, 12, 9)), 7500, self.today)
        self.assertIn("expiry_outside_30_to_60_dte", result["reasons"])

    def test_undefined_risk_rejected(self):
        with self.assertRaises(ValueError):
            assess_proposal(self.proposal(strategy="naked_call"), 7500, self.today)

    def test_bad_input_rejected(self):
        with self.assertRaises(ValueError):
            assess_proposal(self.proposal(net_debit_per_share=Decimal("NaN")), 7500, self.today)

    def test_debit_spread_supported_for_planning(self):
        result = assess_proposal(self.proposal(strategy="bull_call_debit_spread"), 7500, self.today)
        self.assertTrue(result["eligible_for_further_review"])


if __name__ == "__main__":
    unittest.main()
