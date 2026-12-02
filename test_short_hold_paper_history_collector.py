"""Offline transport tests: no broker network access or credentials."""
import io
import json
import unittest
from urllib.parse import urlparse
from short_hold_paper_history_collector import collect, fetch_json, PAPER_HOST


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self
    def __exit__(self, *args):
        self.close()


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        def transport(req, timeout):
            self.calls.append((req.full_url, req.get_method()))
            assert req.full_url.startswith(PAPER_HOST + "/v2/")
            if urlparse(req.full_url).path == "/v2/positions":
                payload = [{"symbol": "TEST", "qty": "10"}]
            else:
                payload = [{"id": "entry", "symbol": "TEST", "status": "filled",
                            "submitted_at": "2026-12-01T20:00:00Z"}]
            return FakeResponse(json.dumps(payload).encode())
        self.transport = transport

    def test_get_only_and_no_automatic_execution(self):
        snapshot = collect(key="fake-paper-key", secret="fake-paper-secret",
                           transport=self.transport)
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(all(method == "GET" for _, method in self.calls))
        self.assertFalse(snapshot["history_complete"])
        self.assertEqual(snapshot["entry_metadata"], {})
        self.assertFalse(snapshot["automatic_time_based_selling_enabled"])
        self.assertEqual(snapshot["orders_submitted"], 0)

    def test_credentials_required(self):
        with self.assertRaises(ValueError):
            collect(key="", secret="")

    def test_invalid_path_rejected(self):
        with self.assertRaises(ValueError):
            fetch_json("https://api.alpaca.markets/v2/orders",
                       key="key", secret="secret", transport=self.transport)

    def test_malformed_order_fails_closed(self):
        def transport(req, timeout):
            payload = [] if "/positions" in req.full_url else [{"symbol": "TEST"}]
            return FakeResponse(json.dumps(payload).encode())
        with self.assertRaises(ValueError):
            collect(key="key", secret="secret", transport=transport)

    def test_bad_positions_fails_closed(self):
        def transport(req, timeout):
            return FakeResponse(json.dumps({"error": "bad"}).encode())
        with self.assertRaises(ValueError):
            collect(key="key", secret="secret", transport=transport)


if __name__ == "__main__":
    unittest.main()
