import unittest
from decimal import Decimal

from alpaca_paper import conservative_open_risk
from swing_split_stop_ledger import addon_quantity, block_risk, verify_split_stops


class SplitStopLedgerTests(unittest.TestCase):
    def setUp(self):
        self.position = {"symbol": "QBTS", "qty": "39", "avg_entry_price": "9.934103",
                         "market_value": "373.62"}
        fields = {"symbol": "QBTS", "side": "sell", "time_in_force": "gtc", "filled_qty": "0"}
        self.stop = dict(fields, id="stop1", qty="38", stop_price="8.12", type="stop", status="held")
        self.oco = dict(fields, id="target1", qty="38", limit_price="13.85", type="limit",
                        status="new", order_class="oco", legs=[self.stop])
        self.target = dict(fields, id="target2", qty="1", limit_price="15.96", type="limit", status="new")
        stop = dict(fields, id="stop2", qty="1", stop_price="7.76", type="stop", status="held")
        self.bracket = {"symbol": "QBTS", "id": "entry", "side": "buy", "status": "filled",
                        "order_class": "bracket", "legs": [self.target, stop]}

    def test_split_coverage_is_used_by_production_ledger(self):
        opened = [self.oco, self.target, self.stop]
        blocks, status = verify_split_stops(self.position, opened, [self.bracket])
        self.assertEqual(status, "verified")
        self.assertEqual(block_risk(blocks, "9.934103"), Decimal("71.110017"))
        ledger = conservative_open_risk([self.position], opened, 7181.98, order_history=[self.bracket])
        self.assertEqual(ledger["total"], 71.110017)
        self.assertEqual(ledger["positions"][0]["source"], "broker_verified_split_stops")
        self.assertEqual(addon_quantity(blocks, "7181.98", "9.934103", "9.73", "7.76", 0, 300, 300), 18)

    def test_conflicting_duplicate_blocks_in_either_order(self):
        for field, value in (("qty", "39"), ("status", "canceled"), ("stop_price", "8.10")):
            conflicting = {**self.stop, field: value}
            for opened in ([self.oco, self.target, conflicting], [conflicting, self.oco, self.target]):
                with self.subTest(field=field, order=opened[0]["id"]):
                    self.assertEqual(verify_split_stops(self.position, opened, [self.bracket])[1],
                                     "conflicting_duplicate_order")
                    ledger = conservative_open_risk([self.position], opened, 7181.98, order_history=[self.bracket])
                    self.assertIn("unverified", ledger["positions"][0]["source"])

    def test_missing_overlap_and_partial_exit(self):
        self.assertFalse(verify_split_stops(self.position, [self.oco], [])[0])
        extra = dict(self.stop, id="extra", qty="1")
        self.assertFalse(verify_split_stops(self.position, [self.oco, self.target, extra], [self.bracket])[0])
        self.position["qty"] = "38"
        self.oco.update(filled_qty="1", status="partially_filled")
        self.assertFalse(verify_split_stops(self.position, [self.oco, self.target], [self.bracket])[0])
        self.stop["qty"] = "37"
        blocks, status = verify_split_stops(self.position, [self.oco, self.target], [self.bracket])
        self.assertEqual(status, "verified")
        self.assertEqual(block_risk(blocks, "9.934103"), Decimal("69.295914"))

    def test_addon_checks_exact_ticker_and_portfolio_risk(self):
        blocks, _ = verify_split_stops(self.position, [self.oco, self.target], [self.bracket])
        args = (blocks, "4789.03", "9.934103", "10")
        self.assertEqual(addon_quantity(*args, "9.64", 0, 100, 100), 2)
        self.assertEqual(addon_quantity(*args, "9.63", 0, 100, 100), 1)
        self.assertEqual(addon_quantity(*args, "9.27", 0, 100, 100), 0)
        self.assertEqual(addon_quantity(*args, "9.64", ".40", 100, 100), 0)
        self.assertEqual(addon_quantity(*args, "9.64", 0, ".30", 100), 0)
