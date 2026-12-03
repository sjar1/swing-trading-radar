"""Offline broker-stop safety cases with no network or account access."""
import unittest
from datetime import datetime, timezone
from short_hold_paper_stop_diagnostics import audit_positions

NOW = datetime(2026, 12, 2, 22, 0, tzinfo=timezone.utc)


class StopDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "environment": "paper", "history_complete": False,
            "generated_at": NOW.isoformat(),
            "positions": [{"symbol": "TEST", "qty": "10"}],
            "orders": [{"id": "s1", "symbol": "TEST", "side": "sell",
                        "type": "stop", "status": "new", "qty": "10",
                        "filled_qty": "0", "stop_price": "9",
                        "time_in_force": "gtc"}],
        }

    def check(self):
        return audit_positions(self.data, now=NOW)

    def test_valid_visible_stop_still_not_full_broker_verification(self):
        row = self.check()["positions"][0]
        self.assertTrue(row["visible_active_gtc_stop"])
        self.assertFalse(row["protective_stop_verified"])
        self.assertIn("order_history_not_certified_complete", row["reasons"])
        self.assertEqual(self.check()["orders_submitted"], 0)

    def test_day_stop_is_not_overnight_coverage(self):
        self.data["orders"][0]["time_in_force"] = "day"
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("stop_not_gtc", row["reasons"])

    def test_canceled_stop_and_expired_target(self):
        self.data["orders"][0]["status"] = "canceled"
        self.data["orders"].append({"id": "t1", "symbol": "TEST", "side": "sell",
                                    "type": "limit", "status": "expired"})
        reasons = self.check()["positions"][0]["reasons"]
        self.assertIn("no_active_stop_visible", reasons)
        self.assertIn("historical_stop_terminal_state_review", reasons)
        self.assertIn("historical_target_expired", reasons)

    def test_limit_is_not_a_stop(self):
        self.data["orders"] = [{"id": "limit", "symbol": "TEST", "side": "sell",
                               "type": "limit", "status": "new", "limit_price": "2.65"}]
        reasons = self.check()["positions"][0]["reasons"]
        self.assertIn("active_sell_limit_without_verified_stop", reasons)

    def test_partial_remaining_quantity(self):
        self.data["orders"][0].update(qty="10", filled_qty="2")
        self.assertIn("stop_remaining_quantity_mismatch", self.check()["positions"][0]["reasons"])

    def test_no_stop_price(self):
        self.data["orders"][0]["stop_price"] = None
        self.assertIn("stop_price_invalid", self.check()["positions"][0]["reasons"])

    def test_held_stop_not_certified_live(self):
        self.data["orders"][0]["status"] = "held"
        self.assertIn("held_stop_activation_unverified", self.check()["positions"][0]["reasons"])

    def test_stale_snapshot(self):
        self.data["generated_at"] = "2026-12-01T00:00:00Z"
        result = self.check()
        self.assertFalse(result["snapshot_fresh"])
        self.assertIn("snapshot_stale_or_invalid", result["positions"][0]["reasons"])

    def test_duplicate_conflict(self):
        self.data["orders"].append(dict(self.data["orders"][0], status="canceled"))
        self.assertIn("conflicting_broker_orders", self.check()["positions"][0]["reasons"])

    def test_missing_orders(self):
        self.data["orders"] = []
        self.assertIn("no_active_stop_visible", self.check()["positions"][0]["reasons"])

    def test_nonpaper_snapshot_never_reports_visible_protection(self):
        self.data["environment"] = "live"
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("paper_environment_unverified", row["reasons"])

    def test_buy_stop_does_not_protect_long_position(self):
        self.data["orders"][0]["side"] = "buy"
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("no_active_stop_visible", row["reasons"])

    def test_stop_for_other_ticker_does_not_count(self):
        self.data["orders"][0]["symbol"] = "OTHER"
        self.assertFalse(self.check()["positions"][0]["visible_active_gtc_stop"])

    def test_future_snapshot_is_invalid(self):
        self.data["generated_at"] = "2026-12-03T00:00:00Z"
        self.assertFalse(self.check()["snapshot_fresh"])

    def test_malformed_orders_list_fails_closed(self):
        self.data["orders"] = None
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("broker_snapshot_lists_invalid", row["reasons"])

    def test_negative_position_quantity_fails_closed(self):
        self.data["positions"][0]["qty"] = "-10"
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("position_quantity_invalid", row["reasons"])

    def test_multiple_stops_never_claim_single_stop_coverage(self):
        self.data["orders"].append(dict(self.data["orders"][0], id="s2"))
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("multiple_active_stops_ambiguous", row["reasons"])

    def test_malformed_nested_leg_fails_closed(self):
        self.data["orders"][0]["legs"] = [{"type": "limit", "status": "new"}]
        row = self.check()["positions"][0]
        self.assertFalse(row["visible_active_gtc_stop"])
        self.assertIn("malformed_broker_order_tree", row["reasons"])

    def test_invalid_snapshot_type_returns_empty_fail_closed(self):
        result = audit_positions(None, now=NOW)
        self.assertEqual(result["positions_count"], 0)
        self.assertFalse(result["snapshot_fresh"])
        self.assertFalse(result["protective_stop_verified"])

    def test_no_broker_account_data_emitted(self):
        self.data["account_id"] = "private"
        self.assertNotIn("private", str(self.check()))


if __name__ == "__main__":
    unittest.main()
