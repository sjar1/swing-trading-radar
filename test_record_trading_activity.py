"""Synthetic intraday activity tests; no broker credentials or network."""
import unittest
from datetime import datetime, timedelta, timezone
from record_trading_activity import build_entry

NOW = datetime(2026, 12, 3, 15, 0, tzinfo=timezone.utc)


class IntradayActivityFreshnessTests(unittest.TestCase):
    def signal(self, seconds=30):
        return {"generated_at": (NOW - timedelta(seconds=seconds)).isoformat(),
                "signals": [{"ticker": "TEST", "qualified": True, "rvol": 1.1}]}

    def paper(self, seconds=15):
        return {"generated_at": (NOW - timedelta(seconds=seconds)).isoformat(),
                "scan_type": "intraday", "orders_submitted_this_run": [{"ticker": "TEST"}]}

    def test_fresh_order_visible(self):
        row = build_entry(self.signal(), self.paper(), now=NOW)
        self.assertEqual(len(row["orders_submitted"]), 1)
        self.assertTrue(row["paper_fresh"])

    def test_previous_day_order_not_repeated(self):
        row = build_entry(self.signal(), self.paper(86400), now=NOW)
        self.assertEqual(row["orders_submitted"], [])
        self.assertFalse(row["paper_fresh"])

    def test_stale_signal_not_qualified(self):
        row = build_entry(self.signal(86400), self.paper(), now=NOW)
        self.assertEqual(row["evaluated"], 0)
        self.assertEqual(row["orders_submitted"], [])

    def test_future_broker_snapshot_not_accepted(self):
        row = build_entry(self.signal(), self.paper(-60), now=NOW)
        self.assertFalse(row["paper_fresh"])

    def test_broker_snapshot_must_follow_signal(self):
        row = build_entry(self.signal(30), self.paper(60), now=NOW)
        self.assertFalse(row["paper_fresh"])

    def test_wrong_scan_type_not_accepted(self):
        paper = self.paper()
        paper["scan_type"] = "swing"
        self.assertEqual(build_entry(self.signal(), paper, now=NOW)["orders_submitted"], [])

    def test_duplicate_snapshot_not_counted_twice(self):
        first = build_entry(self.signal(), self.paper(), now=NOW)
        second = build_entry(self.signal(), self.paper(), now=NOW + timedelta(seconds=20), history=[first])
        self.assertEqual(len(first["orders_submitted"]), 1)
        self.assertEqual(second["orders_submitted"], [])
        self.assertEqual(second["paper_generated_at"], first["paper_generated_at"])

    def test_public_activity_redacts_order_identifiers(self):
        paper = self.paper()
        paper["orders_submitted_this_run"] = [
            {"ticker": "TEST", "qty": 4, "id": "private-id", "client_order_id": "private-client",
             "account_id": "private-account", "limit": 10.25}]
        row = build_entry(self.signal(), paper, now=NOW)
        self.assertEqual(row["orders_submitted"], [{"ticker": "TEST", "qty": 4}])
        self.assertNotIn("private-id", str(row))

    def test_missing_timestamps_fail_closed(self):
        row = build_entry({"signals": [{"ticker": "TEST", "qualified": True}]},
                          {"orders_submitted_this_run": [{"ticker": "TEST"}]}, now=NOW)
        self.assertEqual(row["orders_submitted"], [])
        self.assertFalse(row["signal_fresh"])


if __name__ == "__main__":
    unittest.main()
