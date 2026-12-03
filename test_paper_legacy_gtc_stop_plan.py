import unittest
from datetime import datetime, timedelta, timezone
from paper_legacy_gtc_stop_plan import propose, validate_reference_quotes


class LegacyStopPlanTests(unittest.TestCase):
    def setUp(self):
        self.positions = [{"symbol": s, "qty": q} for s, q in
                          [("SNAP", "91"), ("NU", "55"), ("LUNR", "31"), ("WULF", "27")]]

    def test_review_only_four(self):
        result = propose(self.positions, [])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertEqual(len(result["proposals"]), 4)
        self.assertTrue(all(p["proposed_order"]["time_in_force"] == "gtc" for p in result["proposals"]))

    def test_candidate_prices_not_executable_without_live_validation(self):
        rows = propose(self.positions, [])["proposals"]
        self.assertEqual({r["ticker"]: r["candidate_stop"] for r in rows},
                         {"SNAP": "5.55", "NU": "12.10", "LUNR": "10.68", "WULF": "12.07"})
        self.assertTrue(all(r["price_validated"] is False and r["ready_to_submit"] is False for r in rows))
        self.assertTrue(all(r["status"] == "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION" for r in rows))

    def test_quote_gate_all_fresh_above_stop_still_requires_approval(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        quotes = {t: {"bid": bid, "timestamp": now.isoformat()} for t, bid in
                  [("SNAP", "6.00"), ("NU", "13.00"), ("LUNR", "12.00"), ("WULF", "13.00")]}
        row = validate_reference_quotes(propose(self.positions, []), quotes, now=now)
        self.assertTrue(row["all_quotes_valid"])
        self.assertFalse(row["ready_to_submit"])
        self.assertEqual(row["orders_submitted"], 0)

    def test_quote_at_or_below_stop_fails_closed(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        row = validate_reference_quotes(propose(self.positions, []),
                                        {"SNAP": {"bid": "5.55", "timestamp": now.isoformat()}}, now=now)
        self.assertFalse(row["all_quotes_valid"])
        self.assertEqual(row["rows"][0]["reason"], "STOP_NOT_BELOW_CURRENT_BID")

    def test_stale_quote_fails_closed(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        row = validate_reference_quotes(propose(self.positions, []),
                                        {"SNAP": {"bid": "6.00", "timestamp": (now - timedelta(hours=1)).isoformat()}}, now=now)
        self.assertEqual(row["rows"][0]["reason"], "STALE_OR_FUTURE_QUOTE")

    def test_future_quote_fails_closed(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        row = validate_reference_quotes(propose(self.positions, []),
                                        {"SNAP": {"bid": "6.00", "timestamp": (now + timedelta(minutes=1)).isoformat()}}, now=now)
        self.assertEqual(row["rows"][0]["reason"], "STALE_OR_FUTURE_QUOTE")

    def test_nan_quote_fails_closed(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        row = validate_reference_quotes(propose(self.positions, []),
                                        {"SNAP": {"bid": "NaN", "timestamp": now.isoformat()}}, now=now)
        self.assertEqual(row["rows"][0]["reason"], "INVALID_PRICE")

    def test_conflicting_order_not_quote_approved(self):
        now = datetime(2026, 12, 3, 15, tzinfo=timezone.utc)
        plan = propose(self.positions, [{"symbol": "SNAP", "side": "sell"}])
        row = validate_reference_quotes(plan, {"SNAP": {"bid": "6", "timestamp": now.isoformat()}}, now=now)
        self.assertEqual(row["rows"][0]["reason"], "BROKER_POSITION_OR_ORDER_REVIEW_REQUIRED")

    def test_changed_quantity_blocks(self):
        self.positions[0]["qty"] = "90"
        row = propose(self.positions, [])["proposals"][0]
        self.assertEqual(row["status"], "POSITION_QUANTITY_CHANGED_REVIEW")
        self.assertIsNone(row["proposed_order"])

    def test_existing_stop_blocks(self):
        row = propose(self.positions, [{"symbol": "SNAP", "side": "sell", "type": "stop"}])["proposals"][0]
        self.assertEqual(row["status"], "OPEN_SELL_ORDER_CONFLICT_REVIEW")

    def test_historical_canceled_lunr_stop_not_active_conflict(self):
        history = [{"symbol": "LUNR", "side": "sell", "type": "stop",
                    "status": "canceled", "qty": "31", "stop_price": "9.13"}]
        row = propose(self.positions, history)["proposals"][2]
        self.assertEqual(row["status"], "REQUIRES_FRESH_BROKER_QUOTE_VALIDATION")
        self.assertEqual(row["historical_terminal_sell_orders"], 1)
        self.assertFalse(row["ready_to_submit"])

    def test_nested_active_lunr_sell_blocks(self):
        history = [{"symbol": "LUNR", "side": "buy", "status": "filled",
                    "legs": [{"symbol": "LUNR", "side": "sell", "type": "stop",
                              "status": "new", "qty": "31"}]}]
        row = propose(self.positions, history)["proposals"][2]
        self.assertEqual(row["status"], "OPEN_SELL_ORDER_CONFLICT_REVIEW")
        self.assertIsNone(row["proposed_order"])

    def test_unknown_sell_status_blocks(self):
        row = propose(self.positions, [{"symbol": "LUNR", "side": "sell",
                                        "status": "unrecognized"}])["proposals"][2]
        self.assertEqual(row["status"], "OPEN_SELL_ORDER_CONFLICT_REVIEW")

    def test_nan_and_infinite_quantities_fail_closed(self):
        for invalid in ("NaN", "Infinity", "-Infinity", "oops"):
            with self.subTest(invalid=invalid):
                positions = [dict(p) for p in self.positions]
                positions[0]["qty"] = invalid
                row = propose(positions, [])["proposals"][0]
                self.assertEqual(row["status"], "INVALID_QUANTITY")
                self.assertIsNone(row["proposed_order"])

    def test_missing_position_blocks(self):
        row = propose(self.positions[1:], [])["proposals"][0]
        self.assertIsNone(row["proposed_order"])

    def test_malformed_snapshot_blocks(self):
        self.assertEqual(propose(None, [])["status"], "BLOCKED_INVALID_BROKER_SNAPSHOT")


if __name__ == "__main__":
    unittest.main()
