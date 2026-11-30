"""Offline regression tests for read-only lifecycle classification."""
import unittest
from position_lifecycle import evaluate


class LifecycleClassificationTests(unittest.TestCase):
    def snapshot(self):
        return {
            "equity": 10000,
            "generated_at": "2026-11-30T15:00:00+00:00",
            "execution_diagnostics": {"occupied_position_slots": 4, "swing_position_capacity": 4},
            "positions": [
                {"ticker": "TEST", "shares": "100", "entry": 10, "market_value": 950}
            ],
            "protective_coverage": [
                {"ticker": "TEST", "suggested_stop": 8, "protective_order_visible": False}
            ],
        }

    def test_capacity_is_not_exit_flag(self):
        s = self.snapshot()
        s["protective_coverage"][0]["protective_order_visible"] = True
        s["protective_coverage"][0]["suggested_stop"] = 9.4
        row = evaluate(s)["positions"][0]
        self.assertIn("capacity_occupancy_review", row["review_categories"])
        self.assertFalse(row["review_required"])

    def test_risk_and_missing_stop_coverage(self):
        row = evaluate(self.snapshot())["positions"][0]
        self.assertIn("risk_protection_review", row["review_categories"])
        self.assertIn("entry_risk_above_budget", row["flags"])
        self.assertTrue(row["review_required"])

    def test_stop_and_profit_target_categories(self):
        s = self.snapshot()
        s["positions"][0]["market_value"] = 700
        s["entry_metadata_summary"] = {"TEST": {
            "status": "filled", "entry_filled_at": "2026-11-28T15:00:00+00:00",
            "original_stop": 9, "original_3r_target": 13
        }}
        row = evaluate(s)["positions"][0]
        self.assertIn("reference_stop_review", row["review_categories"])
        self.assertNotIn("profit_target_review", row["review_categories"])
        self.assertIsNotNone(row["holding_age_days"])
        s["positions"][0]["market_value"] = 1400
        target_row = evaluate(s)["positions"][0]
        self.assertIn("profit_target_review", target_row["review_categories"])

    def test_legacy_metadata_remains_unknown(self):
        row = evaluate(self.snapshot())["positions"][0]
        self.assertIsNone(row["original_3r_target"])
        self.assertIsNone(row["holding_age_days"])


if __name__ == "__main__":
    unittest.main()
