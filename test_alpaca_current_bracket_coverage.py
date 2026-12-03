import unittest
from alpaca_paper import verified_current_bracket_stops, conservative_open_risk


class CurrentBracketCoverageTests(unittest.TestCase):
    def setUp(self):
        self.positions = [{"symbol": "LUNR", "qty": "31", "avg_entry_price": "11.38",
                           "market_value": "350"}]
        self.open_orders = [{"id": "exit1", "symbol": "LUNR", "side": "sell",
                             "type": "limit", "status": "new", "qty": "31"}]
        self.history = [{"id": "entry1", "symbol": "LUNR", "side": "buy",
                         "status": "filled", "order_class": "bracket",
                         "legs": [
                             {"id": "exit1", "symbol": "LUNR", "side": "sell",
                              "type": "limit", "status": "new", "qty": "31"},
                             {"id": "exit2", "symbol": "LUNR", "side": "sell",
                              "type": "stop", "status": "held", "qty": "31",
                              "stop_price": "9.13"},
                         ]}]

    def test_verified_held_bracket_counts_as_coverage(self):
        verified = verified_current_bracket_stops(self.positions, self.open_orders, self.history)
        self.assertEqual(verified, {"LUNR": 9.13})
        ledger = conservative_open_risk(self.positions, self.open_orders, 10000, verified)
        self.assertEqual(ledger["positions"][0]["source"], "broker_verified_linked_held_bracket_stop")

    def test_old_canceled_bracket_does_not_count(self):
        self.history[0]["legs"][1]["status"] = "canceled"
        self.assertEqual(verified_current_bracket_stops(self.positions, self.open_orders, self.history), {})

    def test_wrong_quantity_does_not_count(self):
        self.history[0]["legs"][1]["qty"] = "30"
        self.assertEqual(verified_current_bracket_stops(self.positions, self.open_orders, self.history), {})

    def test_missing_active_take_profit_does_not_count(self):
        self.open_orders = []
        self.assertEqual(verified_current_bracket_stops(self.positions, self.open_orders, self.history), {})

    def test_ambiguous_duplicate_brackets_fail_closed(self):
        self.history.append(dict(self.history[0]))
        self.assertEqual(verified_current_bracket_stops(self.positions, self.open_orders, self.history), {})

    def test_linked_oco_covers_remaining_position_after_partial_fill(self):
        parent = {"id": "oco", "symbol": "LUNR", "side": "sell", "type": "limit",
                  "order_class": "oco", "status": "partially_filled", "time_in_force": "gtc",
                  "qty": "35", "filled_qty": "4", "limit_price": "12.92",
                  "legs": [{"id": "stop", "symbol": "LUNR", "side": "sell", "type": "stop",
                            "status": "held", "time_in_force": "gtc", "qty": "31",
                            "filled_qty": "0", "stop_price": "10.68"}]}
        ledger = conservative_open_risk(self.positions, [parent, parent["legs"][0]], 10000)
        self.assertEqual(ledger["positions"][0]["source"], "broker_verified_linked_oco_stop")
        self.assertAlmostEqual(ledger["total"], 21.70)

        for change in ({"qty": "30"}, {"status": "canceled"}, {"time_in_force": "day"}):
            with self.subTest(change=change):
                order = {**parent, "legs": [{**parent["legs"][0], **change}]}
                ledger = conservative_open_risk(self.positions, [order], 10000)
                self.assertEqual(ledger["positions"][0]["source"], "full_budget_reserved_unverified_stop")


if __name__ == "__main__":
    unittest.main()
