import unittest
from paper_stop_reconciliation_report import audit


class StopReconciliationTests(unittest.TestCase):
    def test_unverified_sell_order_does_not_count_as_stop(self):
        data = {"positions": [{"ticker": "LUNR", "shares": "31"}],
                "position_lifecycle_audit": [{"ticker": "LUNR", "open_sell_orders": 1,
                                              "protective_sell_order_visible": False}],
                "execution_diagnostics": {"open_risk_ledger": {"positions": [
                    {"ticker": "LUNR", "source": "full_budget_reserved_unverified_stop"}]}}}
        result = audit(data)
        self.assertEqual(result["unverified_count"], 1)
        self.assertEqual(result["positions"][0]["status"], "BROKER_ORDER_REVIEW_REQUIRED")
        self.assertFalse(result["broker_orders_submitted"])

    def test_visible_stop_requires_full_quantity_verification(self):
        data = {"positions": [{"ticker": "GRAB", "shares": "139"}],
                "position_lifecycle_audit": [{"ticker": "GRAB", "open_sell_orders": 1,
                                              "protective_sell_order_visible": True}],
                "execution_diagnostics": {"open_risk_ledger": {"positions": [
                    {"ticker": "GRAB", "source": "broker_visible_full_quantity_stop"}]}}}
        result = audit(data)
        self.assertEqual(result["unverified_count"], 0)
        self.assertEqual(result["positions"][0]["status"], "VERIFIED_VISIBLE")


if __name__ == "__main__":
    unittest.main()
