import unittest
from alpaca_paper import trade_plan, NEW_ENTRY_REWARD_RISK

class FasterPaperEntryTests(unittest.TestCase):
    def test_downsize_to_remaining_portfolio_risk(self):
        signal = {"price": 31.94, "stop_reference": 26.19}
        full = trade_plan(signal, 7345.68, 9637.41)
        scaled = trade_plan(signal, 7345.68, 9637.41, remaining_risk=33.93)
        self.assertEqual((scaled["qty"], scaled["risk"]), (5, 30.35))
        for field in ("limit", "stop", "target"):
            self.assertEqual(scaled[field], full[field])
        self.assertIsNone(trade_plan(signal, 7345.68, 9637.41, remaining_risk=6.06))
        self.assertEqual(trade_plan(signal, 7345.68, 9637.41, remaining_risk=6.07)["qty"], 1)

    def test_new_entry_uses_one_point_seven_five_reward_to_risk(self):
        self.assertEqual(NEW_ENTRY_REWARD_RISK, 1.75)
        plan = trade_plan({"price": 10.0, "stop_reference": 9.0}, 5000, 5000)
        self.assertIsNotNone(plan)
        self.assertEqual(plan["target"], round(plan["limit"] + 1.75 * (plan["limit"] - plan["stop"]), 2))
        self.assertLessEqual(plan["risk"], 75)

    def test_invalid_stop_rejected(self):
        self.assertIsNone(trade_plan({"price": 10, "stop_reference": 10}, 5000, 5000))

if __name__ == "__main__":
    unittest.main()
