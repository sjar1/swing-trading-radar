"""Regression: unattributed active unknown-side orders cannot verify protection."""
import unittest
from datetime import datetime, timezone

from short_hold_broker_history_reconciliation import reconcile


class UnknownSideExposureTests(unittest.TestCase):
    def test_active_unknown_side_without_symbol_fails_closed(self):
        now = datetime.now(timezone.utc)
        result = reconcile(
            {"symbol": "TEST", "qty": "10"},
            [{"id": "ambiguous", "status": "new", "side": None, "symbol": None}],
            {}, snapshot_at=now.isoformat(), now=now,
        )
        self.assertIn("unattributed_active_unknown_side_order", result["reasons"])
        self.assertFalse(result["protective_stop_verified"])
        self.assertEqual(result["orders_submitted"], 0)

    def test_historical_unknown_side_does_not_trigger_active_guard(self):
        now = datetime.now(timezone.utc)
        result = reconcile(
            {"symbol": "TEST", "qty": "10"},
            [{"id": "historical", "status": "canceled", "side": None, "symbol": None}],
            {}, snapshot_at=now.isoformat(), now=now,
        )
        self.assertNotIn("unattributed_active_unknown_side_order", result["reasons"])


if __name__ == "__main__":
    unittest.main()
