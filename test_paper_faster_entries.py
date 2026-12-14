import unittest
from alpaca_paper import trade_plan

class FasterPaperEntryTests(unittest.TestCase):
    def test_short_hold_preserves_stop_and_requires_reachable_target(self):
        signal = {"price": 9.90, "stop_reference": 9.00, "five_session_upside": 0.20}
        legacy = trade_plan(signal, 5000, 5000)
        plan = trade_plan(signal, 5000, 5000, enforce_short_hold=True)
        self.assertEqual((plan["stop"], plan["qty"], plan["risk"]),
                         (legacy["stop"], legacy["qty"], legacy["risk"]))
        self.assertEqual(plan["target"], 12.00)
        for inputs in ({"five_session_upside": None}, {"five_session_upside": 0.15},
                       {"prior_20d_high": 11.50}):
            with self.subTest(inputs=inputs):
                self.assertIsNone(trade_plan({**signal, **inputs}, 5000, 5000,
                                             enforce_short_hold=True))

    def test_downsize_to_remaining_portfolio_risk(self):
        signal = {"price": 31.94, "stop_reference": 26.19}
        full = trade_plan(signal, 7345.68, 9637.41)
        scaled = trade_plan(signal, 7345.68, 9637.41, remaining_risk=33.93)
        self.assertEqual((scaled["qty"], scaled["risk"]), (4, 30.36))
        for field in ("limit", "stop", "target"):
            self.assertEqual(scaled[field], full[field])
        self.assertIsNone(trade_plan(signal, 7345.68, 9637.41, remaining_risk=7.58))
        self.assertEqual(trade_plan(signal, 7345.68, 9637.41, remaining_risk=7.59)["qty"], 1)

    def test_new_entry_scales_target_and_stop_from_original_distance(self):
        plan = trade_plan({"price": 9.90, "stop_reference": 9.00}, 5000, 5000)
        self.assertEqual((plan["limit"], plan["stop"], plan["target"]), (10.00, 8.75, 12.00))
        self.assertEqual((plan["qty"], plan["risk"]), (60, 75.00))

    def test_widened_stop_must_remain_positive(self):
        self.assertIsNone(trade_plan({"price": 10, "stop_reference": 1}, 5000, 5000))

    def test_invalid_stop_rejected(self):
        self.assertIsNone(trade_plan({"price": 10, "stop_reference": 10}, 5000, 5000))

if __name__ == "__main__":
    unittest.main()
