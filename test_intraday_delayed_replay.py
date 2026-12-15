"""Check historical replay isolation and strictly chronological evaluation."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from intraday_delayed_replay import replay_delayed_sip, replay_symbol


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.start = datetime(2026, 12, 15, 14, 30, tzinfo=timezone.utc)
        self.bars = [{"t": (self.start + timedelta(minutes=i)).isoformat()} for i in range(31)]

    def test_each_signal_only_sees_its_own_bar_and_earlier_prices(self):
        with patch("intraday_delayed_replay.evaluate", return_value=({"strategy": "fixture"}, "qualified")) as evaluate:
            result = replay_symbol({"bars": self.bars}, self.start, self.start + timedelta(minutes=30))
        self.assertEqual(result["status"], "replayed")
        self.assertEqual([len(call.args[0]) for call in evaluate.call_args_list], list(range(22, 31)))
        self.assertEqual(result["signals"][-1]["bar_time"], self.bars[29]["t"])

    def test_delayed_data_has_no_order_side_effect(self):
        with patch("intraday_delayed_replay.api") as api:
            report = replay_delayed_sip({"status": "market_closed"})
        self.assertEqual(report["orders_submitted"], 0)
        api.assert_not_called()

    def test_request_ends_at_least_sixteen_minutes_before_now(self):
        scan = {"status": "scanned", "session": {"open": self.start.isoformat()}}
        now = self.start + timedelta(minutes=46, seconds=28)
        with patch("intraday_delayed_replay.api", return_value={"bars": []}) as api:
            result = replay_delayed_sip(scan, now=now)
        self.assertEqual(result["cutoff"], (self.start + timedelta(minutes=30)).isoformat())
        self.assertTrue(all("feed=sip" in call.args[1] for call in api.call_args_list))
        self.assertEqual(result["orders_submitted"], 0)
