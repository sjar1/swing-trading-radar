import unittest
from second_paper_account_readonly import summarize


class AccountReadOnlyTests(unittest.TestCase):
    def test_separation_and_margin_metadata(self):
        report = summarize({"id": "second", "status": "ACTIVE", "multiplier": "2",
                            "equity": "5000", "pattern_day_trader": False},
                           {"id": "first"})
        self.assertTrue(report["account_separation_verified"])
        self.assertEqual(report["margin_configuration"], "MARGIN_MULTIPLIER_INDICATED")
        self.assertFalse(report["execution_ready"])
        self.assertNotIn("id", report)

    def test_same_account_blocked(self):
        self.assertFalse(summarize({"id": "same"}, {"id": "same"})["account_separation_verified"])

    def test_missing_first_account_blocked(self):
        self.assertFalse(summarize({"id": "second"})["account_separation_verified"])

    def test_nonfinite_numbers_redacted(self):
        self.assertIsNone(summarize({"equity": "NaN"})["equity"])


if __name__ == "__main__":
    unittest.main()
