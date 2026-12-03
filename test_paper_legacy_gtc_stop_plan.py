import unittest
from paper_legacy_gtc_stop_plan import propose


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

    def test_changed_quantity_blocks(self):
        self.positions[0]["qty"] = "90"
        row = propose(self.positions, [])["proposals"][0]
        self.assertEqual(row["status"], "POSITION_QUANTITY_CHANGED_REVIEW")
        self.assertIsNone(row["proposed_order"])

    def test_existing_stop_blocks(self):
        row = propose(self.positions, [{"symbol": "SNAP", "side": "sell", "type": "stop"}])["proposals"][0]
        self.assertEqual(row["status"], "OPEN_SELL_ORDER_CONFLICT_REVIEW")

    def test_missing_position_blocks(self):
        row = propose(self.positions[1:], [])["proposals"][0]
        self.assertIsNone(row["proposed_order"])

    def test_malformed_snapshot_blocks(self):
        self.assertEqual(propose(None, [])["status"], "BLOCKED_INVALID_BROKER_SNAPSHOT")


if __name__ == "__main__":
    unittest.main()
