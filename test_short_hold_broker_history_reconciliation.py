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
            {"id": "stop", "parent_order_id": "entry", "symbol": "TEST", "side": "sell", "type": "stop", "status": "new", "qty": "10", "filled_qty": "0", "stop_price": "9"},
            {"id": "target", "parent_order_id": "entry", "symbol": "TEST", "side": "sell", "type": "limit", "status": "new", "qty": "10", "filled_qty": "0", "limit_price": "12"},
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

if __name__ == "__main__":
    unittest.main()
