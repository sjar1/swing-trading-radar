import unittest
from alpaca_paper import position_lifecycle_audit, legacy_stop_plan


class LifecycleAuditTests(unittest.TestCase):
    def test_legacy_plan_requires_original_stop(self):
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "11.32"}
        result = legacy_stop_plan(p, 10000)
        self.assertEqual(result["status"], "original_stop_reference_required")
        self.assertFalse(result["order_submitted"])

    def test_legacy_plan_caps_entry_risk(self):
        p = {"symbol": "F", "qty": "14", "avg_entry_price": "11.32"}
        self.assertEqual(legacy_stop_plan(p, 10000, 10)["status"], "within_entry_risk_budget")
        self.assertEqual(legacy_stop_plan(p, 100, 10)["status"], "exceeds_entry_risk_budget")
        self.assertEqual(legacy_stop_plan(p, 10000, 12)["status"], "invalid_stop_reference")

    def test_missing_protection_is_review_only(self):
        positions = [{"symbol": "F"}]
        findings = position_lifecycle_audit(positions, [])
        self.assertEqual(findings[0]["review_reason"], "no_visible_protective_stop")
        self.assertEqual(findings[0]["action"], "review_only")

    def test_stop_is_detected(self):
        positions = [{"symbol": "F"}]
        orders = [{"symbol": "F", "side": "sell", "type": "stop", "stop_price": "10"}]
        findings = position_lifecycle_audit(positions, orders)
        self.assertTrue(findings[0]["protective_sell_order_visible"])
        self.assertEqual(findings[0]["review_reason"], "none")

    def test_buy_is_not_protective(self):
        findings = position_lifecycle_audit([{"symbol": "F"}],
            [{"symbol": "F", "side": "buy", "type": "limit"}])
        self.assertFalse(findings[0]["protective_sell_order_visible"])


if __name__ == "__main__":
    unittest.main()
