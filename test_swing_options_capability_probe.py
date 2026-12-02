"""Offline tests for read-only options capability report."""
import unittest
from swing_options_capability_probe import sanitize_account, PAPER_HOST


class TestCapabilityProbe(unittest.TestCase):
    def test_paper_endpoint_only(self):
        self.assertEqual(PAPER_HOST, "https://paper-api.alpaca.markets")

    def test_sanitized(self):
        result = sanitize_account({
            "id": "SECRET_ACCOUNT_ID", "account_number": "SECRET_NUMBER",
            "status": "ACTIVE", "options_trading_level": 2,
            "options_approved_level": 2, "options_buying_power": "1000",
        })
        serialized = str(result)
        self.assertNotIn("SECRET", serialized)
        self.assertFalse(result["orders_enabled"])
        self.assertEqual(result["options_trading_level"], 2)

    def test_unknown_levels_fail_closed(self):
        result = sanitize_account({"options_trading_level": "2", "options_approved_level": True})
        self.assertIsNone(result["options_trading_level"])
        self.assertIsNone(result["options_approved_level"])


if __name__ == "__main__":
    unittest.main()
