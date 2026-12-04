import unittest
from alpaca_paper import trade_plan, NEW_ENTRY_REWARD_RISK

class FasterPaperEntryTests(unittest.TestCase):
    def test_new_entry_uses_three_to_one_reward_to_risk(self):
        self.assertEqual(NEW_ENTRY_REWARD_RISK, 3.0)
        plan = trade_plan({"price": 10.0, "stop_reference": 9.0}, 5000, 5000)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["target"], round(plan["limit"] + 3 * (plan["limit"] - plan["stop"]), 2))
        self.assertLessEqual(plan["risk"], 50)

    def test_invalid_stop_rejected(self):
        self.assertIsNone(trade_plan({"price": 10, "stop_reference": 10}, 5000, 5000))

if __name__ == "__main__":
    unittest.main()
