import io
import json
import unittest
from unittest.mock import patch
from paper_gtc_stop_readonly_preflight import fetch_quotes, preflight


class FakeResponse:
    def __init__(self, data):
        self.data = io.BytesIO(json.dumps(data).encode())
    def __enter__(self):
        return self.data
    def __exit__(self, *_):
        self.data.close()


class ReadOnlyPreflightTests(unittest.TestCase):
    def test_quote_fetch_uses_get_and_iex(self):
        requests = []
        def transport(req, timeout):
            requests.append(req)
            return FakeResponse({"quotes": {"SNAP": {"bp": 6.0, "t": "2026-12-03T15:00:00Z"}}})
        quotes = fetch_quotes(key="fake", secret="fake", transport=transport)
        self.assertEqual(quotes["SNAP"]["bid"], 6.0)
        self.assertEqual(requests[0].get_method(), "GET")
        self.assertIn("feed=iex", requests[0].full_url)
        self.assertEqual(len(requests), 1)

    def test_preflight_never_returns_order_ids_or_approves(self):
        positions = [{"symbol": t, "qty": q} for t, q in
                     [("SNAP", "91"), ("NU", "55"), ("LUNR", "31"), ("WULF", "27")]]
        with patch("paper_gtc_stop_readonly_preflight.collect", return_value={
                "positions": positions, "orders": [{"id": "private-order", "symbol": "SNAP", "side": "sell"}]}), \
             patch("paper_gtc_stop_readonly_preflight.fetch_quotes", return_value={}):
            result = preflight(key="fake", secret="fake")
        self.assertFalse(result["ready_to_submit"])
        self.assertEqual(result["orders_submitted"], 0)
        self.assertNotIn("private-order", json.dumps(result))
        self.assertEqual(result["proposals"][0]["position_status"], "OPEN_SELL_ORDER_CONFLICT_REVIEW")


if __name__ == "__main__":
    unittest.main()
