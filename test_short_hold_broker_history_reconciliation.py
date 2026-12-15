import unittest
from datetime import datetime, timezone
from short_hold_broker_history_reconciliation import reconcile

NOW = datetime(2026, 12, 2, 20, 0, tzinfo=timezone.utc)
STAMP = NOW.isoformat()
class BrokerHistoryTests(unittest.TestCase):
    def setUp(self):
        self.position = {"symbol": "TEST", "qty": "10"}
        self.meta = {"TEST": {"status": "filled", "entry_filled_at": STAMP, "entry_order_id": "entry"}}
        self.orders = [
            {"id": "entry", "symbol": "TEST", "side": "buy", "type": "limit", "status": "filled", "qty": "10", "filled_qty": "10", "filled_avg_price": "10"},
            {"id": "stop", "parent_order_id": "entry", "symbol": "TEST", "side": "sell", "type": "stop", "status": "new", "qty": "10", "filled_qty": "0", "stop_price": "9", "time_in_force": "gtc"},
            {"id": "target", "parent_order_id": "entry", "symbol": "TEST", "side": "sell", "type": "limit", "status": "new", "qty": "10", "filled_qty": "0", "limit_price": "12", "time_in_force": "gtc"},
        ]
    def check(self):
        return reconcile(self.position, self.orders, self.meta, snapshot_at=STAMP, now=NOW)
    def test_verified_pair_read_only(self):
        result = self.check()
        self.assertTrue(result["reconciled"])
        self.assertTrue(result["protective_stop_verified"])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertFalse(result["automatic_time_based_selling_enabled"])
    def test_missing_stop(self):
        self.orders.pop(1)
        self.assertIn("active_bracket_pair_not_unique", self.check()["reasons"])
    def test_unlinked_stop(self):
        self.orders[1]["parent_order_id"] = None
        self.assertIn("bracket_linkage_unverified", self.check()["reasons"])
    def test_partial_fill(self):
        self.orders[1].update(status="partially_filled", filled_qty="2")
        self.position["qty"] = "8"
        self.assertIn("partial_exit_fill_requires_review", self.check()["reasons"])
    def test_stale(self):
        self.assertIn("snapshot_stale_or_invalid", reconcile(self.position, self.orders, self.meta, snapshot_at="2026-12-01T00:00:00Z", now=NOW)["reasons"])
    def test_historical_fill(self):
        self.orders.append({"id":"old", "symbol":"TEST", "side":"sell", "type":"limit", "status":"filled", "qty":"2", "filled_qty":"2"})
        self.assertIn("historical_exit_fills_require_position_reconciliation", self.check()["reasons"])
    def test_canceled_partially_filled_exit_is_counted(self):
        self.orders.append({"id": "old", "symbol": "TEST", "side": "sell", "type": "limit", "status": "canceled", "qty": "3", "filled_qty": "2"})
        self.position["qty"] = "8"
        result = self.check()
        self.assertEqual(result["historical_exit_filled_qty"], "2")
        self.assertIn("partial_exit_fill_requires_review", result["reasons"])
        self.assertIn("historical_exit_fills_require_position_reconciliation", result["reasons"])
    def test_position_ledger_mismatch(self):
        self.orders.append({"id": "old", "symbol": "TEST", "side": "sell", "type": "limit", "status": "filled", "qty": "2", "filled_qty": "2"})
        self.assertIn("entry_exit_position_ledger_mismatch", self.check()["reasons"])
    def test_wrong_reward_risk_ratio(self):
        self.orders[2]["limit_price"] = "13"
        self.assertIn("two_to_one_target_unverified", self.check()["reasons"])
    def test_missing_entry_fill_price(self):
        self.orders[0].pop("filled_avg_price")
        self.assertIn("entry_fill_price_unverified", self.check()["reasons"])
    def test_missing_entry(self):
        self.orders.pop(0)
        self.assertIn("entry_order_not_broker_verified", self.check()["reasons"])
    def test_duplicate_conflict(self):
        self.orders.append(dict(self.orders[1], qty="7"))
        self.assertIn("conflicting_order_history", self.check()["reasons"])
    def test_missing_stop_price(self):
        self.orders[1].pop("stop_price")
        self.assertIn("protective_stop_price_unverified", self.check()["reasons"])

    def test_nested_bracket_legs(self):
        entry = dict(self.orders[0])
        entry["legs"] = [dict(self.orders[1]), dict(self.orders[2])]
        for leg in entry["legs"]:
            leg.pop("parent_order_id")
        self.orders = [entry]
        self.assertTrue(self.check()["reconciled"])

    def test_duplicate_active_stop_fails_closed(self):
        self.orders.append(dict(self.orders[1], id="another-stop"))
        self.assertIn("active_bracket_pair_not_unique", self.check()["reasons"])

    def test_future_snapshot_fails_closed(self):
        future = "2026-12-02T20:01:00+00:00"
        result = reconcile(self.position, self.orders, self.meta, snapshot_at=future, now=NOW)
        self.assertIn("snapshot_stale_or_invalid", result["reasons"])

    def test_unknown_exit_status_fails_closed(self):
        self.orders[1]["status"] = "unexpected"
        self.assertIn("unknown_exit_status", self.check()["reasons"])

    def test_zero_position_quantity_fails_closed(self):
        self.position["qty"] = "0"
        self.assertIn("invalid_position", self.check()["reasons"])

    def test_broken_stop_quantity_fails_closed(self):
        self.orders[1]["qty"] = "9"
        self.assertIn("remaining_exit_quantity_mismatch", self.check()["reasons"])

    def test_negative_risk_fails_closed(self):
        self.orders[1]["stop_price"] = "11"
        self.assertIn("two_to_one_target_unverified", self.check()["reasons"])

    def test_read_only_even_when_rejected(self):
        self.orders.pop(1)
        result = self.check()
        self.assertEqual(result["action"], "REVIEW_ONLY")
        self.assertEqual(result["orders_submitted"], 0)
        self.assertEqual(result["orders_cancelled"], 0)
        self.assertFalse(result["automatic_time_based_selling_enabled"])

    def test_overfilled_exit_fails_closed(self):
        self.orders[1]["filled_qty"] = "11"
        self.assertIn("invalid_exit_fill_quantities", self.check()["reasons"])

    def test_negative_exit_fill_fails_closed(self):
        self.orders[1]["filled_qty"] = "-1"
        self.assertIn("invalid_exit_fill_quantities", self.check()["reasons"])

    def test_unattributed_sell_fails_closed(self):
        self.orders.append({"id": "mystery", "side": "sell", "type": "stop",
                            "status": "new", "qty": "10", "filled_qty": "0"})
        self.assertIn("unattributed_exit_order", self.check()["reasons"])

    def test_unattributed_active_buy_fails_closed(self):
        self.orders.append({"id": "unknown-buy", "side": "buy", "type": "limit",
                            "status": "new", "qty": "2", "filled_qty": "0"})
        result = self.check()
        self.assertIn("unattributed_active_entry_order", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_unattributed_canceled_buy_does_not_block(self):
        self.orders.append({"id": "old-buy", "side": "buy", "type": "limit",
                            "status": "canceled", "qty": "2", "filled_qty": "0"})
        self.assertTrue(self.check()["reconciled"])

    def test_unknown_order_side_fails_closed(self):
        self.orders.append({"id": "unknown", "symbol": "TEST", "side": "other",
                            "type": "market", "status": "new", "qty": "1", "filled_qty": "0"})
        self.assertIn("unknown_order_side", self.check()["reasons"])

    def test_entry_symbol_mismatch_fails_closed(self):
        self.orders[0]["symbol"] = "OTHER"
        result = self.check()
        self.assertIn("entry_symbol_mismatch", result["reasons"])
        self.assertIn("entry_order_not_broker_verified", result["reasons"])

    def test_active_partial_exit_requires_review(self):
        self.orders[1]["status"] = "partially_filled"
        self.orders[1]["filled_qty"] = "2"
        self.position["qty"] = "8"
        self.orders[2]["qty"] = "8"
        self.assertIn("active_partial_fill_requires_review", self.check()["reasons"])

    def test_missing_broker_history_fails_closed(self):
        result = reconcile(self.position, None, self.meta, snapshot_at=STAMP, now=NOW)
        self.assertFalse(result["reconciled"])
        self.assertIn("broker_order_history_missing", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_invalid_entry_metadata_fails_closed(self):
        result = reconcile(self.position, self.orders, None, snapshot_at=STAMP, now=NOW)
        self.assertIn("entry_metadata_invalid", result["reasons"])
        self.assertFalse(result["reconciled"])

    def test_empty_order_history_fails_closed(self):
        result = reconcile(self.position, [], self.meta, snapshot_at=STAMP, now=NOW)
        self.assertIn("broker_order_history_missing", result["reasons"])

    def test_entry_position_mismatch_without_exits(self):
        self.position["qty"] = "9"
        result = self.check()
        self.assertIn("entry_exit_position_ledger_mismatch", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_entry_fill_greater_than_position_without_exits(self):
        self.orders[0]["filled_qty"] = "12"
        self.assertIn("entry_exit_position_ledger_mismatch", self.check()["reasons"])

    def test_entry_fill_missing_with_no_exits(self):
        self.orders[0].pop("filled_qty")
        result = self.check()
        self.assertIn("entry_filled_quantity_unverified", result["reasons"])
        self.assertIn("entry_exit_position_ledger_mismatch", result["reasons"])

    def test_nested_leg_missing_id_fails_closed(self):
        self.orders = [dict(self.orders[0], legs=[dict(self.orders[1], id=None), dict(self.orders[2])])]
        result = self.check()
        self.assertIn("malformed_nested_order_history", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_nested_legs_wrong_type_fails_closed(self):
        self.orders[0]["legs"] = {"id": "stop"}
        result = self.check()
        self.assertIn("malformed_nested_order_history", result["reasons"])

    def test_nested_non_object_leg_fails_closed(self):
        self.orders[0]["legs"] = ["not-an-order"]
        result = self.check()
        self.assertIn("malformed_nested_order_history", result["reasons"])

    def test_conflicting_duplicate_stop_price_fails_closed(self):
        self.orders.append(dict(self.orders[1], stop_price="8"))
        result = self.check()
        self.assertIn("conflicting_order_history", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_conflicting_duplicate_target_price_fails_closed(self):
        self.orders.append(dict(self.orders[2], limit_price="13"))
        self.assertIn("conflicting_order_history", self.check()["reasons"])

    def test_conflicting_duplicate_entry_fill_price_fails_closed(self):
        self.orders.append(dict(self.orders[0], filled_avg_price="11"))
        self.assertIn("conflicting_order_history", self.check()["reasons"])

    def test_identical_duplicate_order_remains_valid(self):
        self.orders.append(dict(self.orders[1]))
        self.assertTrue(self.check()["reconciled"])

    def test_future_entry_fill_fails_closed(self):
        self.meta["TEST"]["entry_filled_at"] = "2026-12-02T20:01:00+00:00"
        result = self.check()
        self.assertIn("entry_fill_timestamp_invalid", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_malformed_entry_fill_timestamp_fails_closed(self):
        self.meta["TEST"]["entry_filled_at"] = "yesterday"
        self.assertIn("entry_fill_timestamp_invalid", self.check()["reasons"])

    def test_naive_entry_fill_timestamp_fails_closed(self):
        self.meta["TEST"]["entry_filled_at"] = "2026-12-02T19:00:00"
        self.assertIn("entry_fill_timestamp_invalid", self.check()["reasons"])

    def test_valid_prior_entry_fill_timestamp(self):
        self.meta["TEST"]["entry_filled_at"] = "2026-12-01T19:00:00+00:00"
        self.assertTrue(self.check()["reconciled"])

    def test_non_object_position_fails_closed(self):
        result = reconcile("not a position", self.orders, self.meta, snapshot_at=STAMP, now=NOW)
        self.assertIn("invalid_position_record", result["reasons"])
        self.assertFalse(result["reconciled"])

    def test_non_object_entry_metadata_fails_closed(self):
        self.meta["TEST"] = "bad metadata"
        result = self.check()
        self.assertIn("entry_metadata_invalid", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_list_entry_metadata_fails_closed(self):
        self.meta["TEST"] = ["filled"]
        self.assertIn("entry_metadata_invalid", self.check()["reasons"])


    def test_day_stop_fails_overnight_verification(self):
        self.orders[1]["time_in_force"] = "day"
        result = self.check()
        self.assertIn("overnight_exit_time_in_force_unverified", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_day_target_fails_overnight_verification(self):
        self.orders[2]["time_in_force"] = "day"
        self.assertIn("overnight_exit_time_in_force_unverified", self.check()["reasons"])

    def test_missing_exit_tif_fails_closed(self):
        self.orders[1].pop("time_in_force")
        self.assertIn("overnight_exit_time_in_force_unverified", self.check()["reasons"])

    def test_conflicting_duplicate_tif_fails_closed(self):
        self.orders.append(dict(self.orders[1], time_in_force="day"))
        result = self.check()
        self.assertIn("conflicting_order_history", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])


    def test_missing_active_stop_filled_qty_fails_closed(self):
        self.orders[1].pop("filled_qty")
        result = self.check()
        self.assertIn("invalid_exit_fill_quantities", result["reasons"])
        self.assertIn("remaining_exit_quantity_mismatch", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_missing_active_target_filled_qty_fails_closed(self):
        self.orders[2].pop("filled_qty")
        result = self.check()
        self.assertIn("invalid_exit_fill_quantities", result["reasons"])
        self.assertIn("remaining_exit_quantity_mismatch", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_stop_limit_without_limit_price_fails_closed(self):
        self.orders[1]["type"] = "stop_limit"
        result = self.check()
        self.assertIn("protective_stop_limit_price_unverified", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_stop_limit_above_trigger_fails_closed(self):
        self.orders[1].update(type="stop_limit", limit_price="9.50")
        self.assertIn("protective_stop_limit_price_unverified", self.check()["reasons"])

    def test_stop_limit_below_trigger_can_verify(self):
        self.orders[1].update(type="stop_limit", limit_price="8.95")
        self.assertTrue(self.check()["protective_stop_verified"])

    def test_stop_limit_non_numeric_limit_fails_closed(self):
        self.orders[1].update(type="stop_limit", limit_price="nan")
        self.assertIn("protective_stop_limit_price_unverified", self.check()["reasons"])

    def test_entry_overfill_fails_closed_even_if_position_matches(self):
        self.orders[0]["filled_qty"] = "11"
        self.position["qty"] = "11"
        for order in self.orders[1:]:
            order["qty"] = "11"
        result = self.check()
        self.assertIn("entry_filled_quantity_unverified", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])

    def test_entry_missing_ordered_quantity_fails_closed(self):
        self.orders[0].pop("qty")
        result = self.check()
        self.assertIn("entry_filled_quantity_unverified", result["reasons"])
        self.assertFalse(result["reconciled"])

    def test_entry_negative_ordered_quantity_fails_closed(self):
        self.orders[0]["qty"] = "-10"
        self.assertIn("entry_filled_quantity_unverified", self.check()["reasons"])

    def test_entry_non_numeric_ordered_quantity_fails_closed(self):
        self.orders[0]["qty"] = "unknown"
        self.assertIn("entry_filled_quantity_unverified", self.check()["reasons"])

    def test_pending_add_on_buy_blocks_protective_verification(self):
        self.orders.append({"id": "addon", "symbol": "TEST", "side": "buy",
                            "type": "limit", "status": "new", "qty": "2",
                            "filled_qty": "0", "limit_price": "10"})
        result = self.check()
        self.assertIn("pending_entry_changes_position_exposure", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])
        self.assertEqual(result["orders_submitted"], 0)

    def test_pending_buy_other_symbol_does_not_block(self):
        self.orders.append({"id": "other", "symbol": "OTHER", "side": "buy",
                            "type": "limit", "status": "accepted", "qty": "2",
                            "filled_qty": "0", "limit_price": "10"})
        self.assertTrue(self.check()["protective_stop_verified"])

    def test_canceled_add_on_does_not_block(self):
        self.orders.append({"id": "addon", "symbol": "TEST", "side": "buy",
                            "type": "limit", "status": "canceled", "qty": "2",
                            "filled_qty": "0", "limit_price": "10"})
        self.assertTrue(self.check()["protective_stop_verified"])

    def test_partially_filled_add_on_blocks(self):
        self.orders.append({"id": "addon", "symbol": "TEST", "side": "buy",
                            "type": "limit", "status": "partially_filled", "qty": "2",
                            "filled_qty": "1", "limit_price": "10"})
        self.assertIn("pending_entry_changes_position_exposure", self.check()["reasons"])

if __name__ == "__main__":
    unittest.main()
