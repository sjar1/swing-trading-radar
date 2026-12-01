"""No-network tests for Alpaca PAPER read-only evidence adapter."""
import unittest
from intraday_alpaca_paper_readonly import (
    build_paper_get, fetch_paper_evidence, fetch_all_paper_orders, PaperReadOnlyBlocked
)


class PaperReadOnlyTests(unittest.TestCase):
    def test_only_paper_host_and_allowlisted_get_paths(self):
        url = build_paper_get("/v2/account")
        self.assertEqual(url, "https://paper-api.alpaca.markets/v2/account")
        for path in ["https://api.alpaca.markets/v2/orders", "/v2/orders/123", "/v2/orders/../account", "/v2/clock"]:
            with self.subTest(path=path):
                with self.assertRaises(PaperReadOnlyBlocked):
                    build_paper_get(path)

    def test_no_implicit_network_transport(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            fetch_paper_evidence("/v2/account")

    def test_only_get_is_injected(self):
        calls = []
        def fake(method, url):
            calls.append((method,url))
            return {"id": "paper-account"}
        self.assertEqual(fetch_paper_evidence("/v2/account",transport=fake)["id"], "paper-account")
        self.assertEqual(calls[0][0], "GET")
        self.assertTrue(calls[0][1].startswith("https://paper-api.alpaca.markets/"))

    def test_query_injection_rejected(self):
        for params in [{"method": "POST"}, {"url": "https://example.com"}, {"x": []}]:
            with self.assertRaises(PaperReadOnlyBlocked):
                build_paper_get("/v2/orders",params)

    def test_paginated_orders_and_completion(self):
        calls = []
        def fake(method, url):
            calls.append(url)
            if len(calls)==1:
                return [{"id":"a","submitted_at":"2026-12-01T00:00:00Z"},{"id":"b","submitted_at":"2026-12-01T00:00:01Z"}]
            return [{"id":"c","submitted_at":"2026-12-01T00:00:02Z"}]
        result = fetch_all_paper_orders(fake,max_pages=3,page_size=2)
        self.assertTrue(result["complete"])
        self.assertEqual(len(result["orders"]),3)
        self.assertIn("after=",calls[1])
        self.assertFalse(result["execution_enabled"])

    def test_page_cap_is_not_certified_complete(self):
        def fake(method,url):
            return [{"id":"a","submitted_at":"2026-12-01T00:00:00Z"}]
        result = fetch_all_paper_orders(fake,max_pages=1,page_size=1)
        self.assertFalse(result["complete"])
        self.assertFalse(result["execution_enabled"])

    def test_invalid_order_blocks(self):
        with self.assertRaises(PaperReadOnlyBlocked):
            fetch_all_paper_orders(lambda method,url:[{"not_id":"x"}],page_size=1)


    def test_duplicate_order_id_across_pages_fails_closed(self):
        calls = []
        def fake(method, url):
            calls.append(url)
            if len(calls) == 1:
                return [{"id": "o1", "submitted_at": "2026-12-01T00:00:00Z"}]
            return [{"id": "o1", "submitted_at": "2026-12-01T00:00:00Z"}]
        with self.assertRaises(PaperReadOnlyBlocked):
            fetch_all_paper_orders(fake, max_pages=2, page_size=1)

    def test_duplicate_order_id_within_page_fails_closed(self):
        page = [{"id": "o1", "submitted_at": "2026-12-01T00:00:00Z"},
                {"id": "o1", "submitted_at": "2026-12-01T00:00:01Z"}]
        with self.assertRaises(PaperReadOnlyBlocked):
            fetch_all_paper_orders(lambda method, url: page, page_size=2)


    def test_ambiguous_full_page_timestamp_boundary_blocks(self):
        page = [{"id": "o1", "submitted_at": "2026-12-01T00:00:00Z"},
                {"id": "o2", "submitted_at": "2026-12-01T00:00:00Z"}]
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "ambiguous_timestamp_page_boundary"):
            fetch_all_paper_orders(lambda method, url: page, page_size=2)

    def test_partial_page_same_timestamp_can_finish(self):
        page = [{"id": "o1", "submitted_at": "2026-12-01T00:00:00Z"},
                {"id": "o2", "submitted_at": "2026-12-01T00:00:00Z"}]
        result = fetch_all_paper_orders(lambda method, url: page, page_size=3)
        self.assertTrue(result["complete"])


if __name__ == "__main__":
    unittest.main()
