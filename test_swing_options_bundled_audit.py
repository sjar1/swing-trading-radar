import unittest
from swing_options_bundled_audit import collect_candidates, summarize_inventory

class TestBundledAudit(unittest.TestCase):
    def test_pagination_and_deduplication(self):
        tokens = []
        def fetch(token):
            tokens.append(token)
            if token is None:
                return {"option_contracts": [{"symbol": "A", "status": "active", "open_interest": "200"}], "next_page_token": "p2"}
            return {"option_contracts": [{"symbol": "A", "status": "active", "open_interest": "200"}, {"symbol": "B", "status": "active", "open_interest": "100"}]}
        selected, pages, more = collect_candidates(fetch)
        self.assertEqual([x["symbol"] for x in selected], ["A", "B"])
        self.assertEqual((pages, more), (2, False))
        self.assertEqual(tokens, [None, "p2"])
    def test_bounded_three_pages(self):
        calls = []
        def fetch(token):
            calls.append(token)
            return {"option_contracts": [], "next_page_token": str(len(calls))}
        selected, pages, more = collect_candidates(fetch)
        self.assertEqual((len(selected), pages, more), (0, 3, True))
    def test_bad_pagination_rejected(self):
        def fetch(token):
            return {"option_contracts": [], "next_page_token": "same"}
        with self.assertRaises(ValueError):
            collect_candidates(fetch)
    def test_inventory_never_verifies_risk(self):
        r = summarize_inventory([{"asset_class": "us_option"}, {"asset_class": "us_equity"}],
                                [{"asset_class": "us_option"}])
        self.assertEqual(r["open_option_positions_count"], 1)
        self.assertEqual(r["open_option_orders_count"], 1)
        self.assertFalse(r["portfolio_risk_verified"])
    def test_full_page_oi_selection_not_truncated_at_twenty(self):
        def fetch(token):
            return {"option_contracts": [{"symbol": f"S{i}", "status": "active", "open_interest": "200"} for i in range(75)]}
        selected, pages, more = collect_candidates(fetch)
        self.assertEqual((len(selected), pages, more), (60, 1, False))
    def test_order_type_counts_and_unverified_completeness(self):
        r = summarize_inventory([], [{"type": "stop", "asset_class": "us_equity"}, {"type": "limit"}])
        self.assertEqual(r["open_order_type_counts"], {"stop": 1, "limit": 1})
        self.assertEqual(r["orders_missing_asset_class_count"], 1)
        self.assertFalse(r["open_orders_completeness_verified"])
    def test_inventory_malformed_fails(self):
        with self.assertRaises(ValueError):
            summarize_inventory({}, [])

if __name__ == "__main__":
    unittest.main()
