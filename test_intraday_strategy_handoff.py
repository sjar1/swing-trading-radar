"""Exercise the capped strategy handoff using offline scanner snapshots."""

import unittest

from intraday_strategy_handoff import preview_handoff


class StrategyHandoffTests(unittest.TestCase):
    def setUp(self):
        self.signal = {"symbol": "HIMS", "strategy": "vwap_reclaim", "qty": 30,
                       "limit_price": "11.75", "stop_loss": {"stop_price": "11.50"},
                       "take_profit": {"limit_price": "12.50"}}
        self.scan = {"mode": "PAPER_DRY_RUN", "orders_submitted": 0, "status": "scanned",
                     "starting_capacity": {"open_positions": 0, "open_orders": 0, "exposure": 2000},
                     "session": {"date": "2026-12-15"}, "signals": [self.signal]}

    def test_one_share_preview(self):
        self.scan["signals"].append({**self.signal, "symbol": "UPST"})
        result = preview_handoff(self.scan)
        self.assertEqual(result["status"], "preview_ready")
        self.assertEqual(result["preview"]["order"]["qty"], "1")
        self.assertEqual(result["preview"]["order"]["symbol"], "HIMS")
        self.assertEqual(result["preview"]["planned_risk"], "0.25")

    def test_open_inventory_blocks(self):
        for key in ("open_positions", "open_orders"):
            with self.subTest(key=key):
                self.scan["starting_capacity"].update(open_positions=0, open_orders=0)
                self.scan["starting_capacity"][key] = 1
                self.assertEqual(preview_handoff(self.scan)["status"], "paper_account_not_flat")

    def test_excess_risk_blocks(self):
        self.signal["stop_loss"]["stop_price"] = "10.50"
        self.signal["take_profit"]["limit_price"] = "14.00"
        self.assertEqual(preview_handoff(self.scan)["status"], "no_valid_handoff")

    def test_insufficient_exposure_blocks(self):
        self.scan["starting_capacity"]["exposure"] = 10
        self.assertEqual(preview_handoff(self.scan)["status"], "no_valid_handoff")

    def test_invalid_symbol_does_not_hide_next_valid_signal(self):
        self.scan["signals"].insert(0, {**self.signal, "symbol": "SPY"})
        result = preview_handoff(self.scan)
        self.assertEqual(result["preview"]["order"]["symbol"], "HIMS")
        self.assertEqual(result["rejections"][0]["symbol"], "SPY")

    def test_reports_with_broker_writes_are_refused(self):
        self.scan["orders_submitted"] = 1
        with self.assertRaises(ValueError):
            preview_handoff(self.scan)
