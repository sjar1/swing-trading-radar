import unittest
from intraday_alpaca_paper_reconciliation_diagnostic import compare_snapshot, run
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked


class ReconciliationDiagnosticTests(unittest.TestCase):
    def test_discrepancy_is_not_certification(self):
        result = compare_snapshot({"positions": [{"ticker": "F", "shares": "14"},
                                                  {"ticker": "GRAB", "shares": "139"}]}, [])
        self.assertEqual(result["quantity_discrepancy_symbols"], ["F", "GRAB"])
        self.assertFalse(result["same_account_proven"])
        self.assertFalse(result["execution_enabled"])
    def test_equal_positions_do_not_prove_same_account(self):
        result = compare_snapshot({"positions": [{"ticker": "F", "shares": "14"}]},
                                  [{"symbol": "F", "qty": "14"}])
        self.assertTrue(result["position_match"])
        self.assertFalse(result["same_account_proven"])
        self.assertFalse(result["trading_certified"])
    def test_invalid_quantities_fail_closed(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            compare_snapshot({"positions": [{"ticker": "F", "shares": "nan"}]}, [])
    def test_duplicate_positions_fail_closed(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            compare_snapshot({"positions": []}, [{"symbol": "F", "qty": "1"}, {"symbol": "F", "qty": "2"}])
    def test_opt_in_required_before_transport(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            run(env={"INTRADAY_PAPER_ORDERS": "0"},
                transport_factory=lambda *args: self.fail("must not connect"))


if __name__ == "__main__":
    unittest.main()
