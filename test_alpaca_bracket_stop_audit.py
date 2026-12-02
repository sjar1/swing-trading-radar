import unittest
from alpaca_paper import bracket_stop_relationship_audit


class BracketStopAuditTests(unittest.TestCase):
    def setUp(self):
        self.positions = [{"symbol": "LUNR", "qty": "31"}]
        self.orders = [{
            "id": "parent", "symbol": "LUNR", "side": "buy",
            "status": "filled", "order_class": "bracket",
            "legs": [
                {"symbol": "LUNR", "side": "sell", "type": "limit",
                 "status": "new", "qty": "31", "parent_order_id": "parent"},
                {"symbol": "LUNR", "side": "sell", "type": "stop",
                 "status": "held", "qty": "31", "stop_price": "9.13",
                 "parent_order_id": "parent"},
            ],
        }]

    def test_linked_held_stop_is_verified_read_only(self):
        result = bracket_stop_relationship_audit(self.positions, self.orders)[0]
        self.assertTrue(result["held_bracket_stop_verified"])
        self.assertEqual(result["action"], "READ_ONLY")

    def test_unlinked_stop_fails_closed(self):
        self.orders[0]["legs"][1]["parent_order_id"] = "other"
        self.assertFalse(bracket_stop_relationship_audit(self.positions, self.orders)[0]["held_bracket_stop_verified"])

    def test_partial_stop_fails_closed(self):
        self.orders[0]["legs"][1]["qty"] = "20"
        self.assertFalse(bracket_stop_relationship_audit(self.positions, self.orders)[0]["held_bracket_stop_verified"])


if __name__ == "__main__":
    unittest.main()
