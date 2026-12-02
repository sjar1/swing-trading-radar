"""Offline tests of sanitized options market-data probe; no network."""
import unittest
from swing_options_market_data_probe import summarize_contracts, summarize_snapshot, PAPER, DATA


class TestMarketDataProbe(unittest.TestCase):
    def test_paper_and_data_hosts(self):
        self.assertEqual(PAPER, "https://paper-api.alpaca.markets")
        self.assertEqual(DATA, "https://data.alpaca.markets")

    def test_contract_counts_and_sample(self):
        result = summarize_contracts({"option_contracts": [
            {"symbol": "SPY270115C00600000", "status": "active"},
            {"symbol": "SPY270115P00600000", "status": "inactive"}],
            "next_page_token": "next"})
        self.assertEqual(result["active_contracts_returned"], 1)
        self.assertTrue(result["pagination_present"])

    def test_empty_contracts(self):
        result = summarize_contracts({"option_contracts": []})
        self.assertIsNone(result["sample_contract_symbol"])

    def test_quote_summary_no_price_leak(self):
        symbol = "SPY270115C00600000"
        result = summarize_snapshot({"snapshots": {symbol: {
            "latestQuote": {"bp": 1.1, "ap": 1.2, "t": "2026-12-02T15:00:00Z"},
            "latestTrade": {"p": 1.15}}}}, symbol)
        self.assertTrue(result["quote_present"])
        self.assertNotIn("1.2", str(result))

    def test_missing_snapshot(self):
        result = summarize_snapshot({"snapshots": {}}, "SPY270115C00600000")
        self.assertFalse(result["snapshot_returned"])

    def test_malformed_response(self):
        with self.assertRaises(ValueError):
            summarize_contracts({"wrong": []})


if __name__ == "__main__":
    unittest.main()
