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
    def test_matching_protective_stop_is_not_risk_certification(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10", "asset_class": "us_equity"}],
                                [{"symbol": "TEST", "qty": "10", "side": "sell", "type": "stop", "asset_class": "us_equity"}])
        self.assertEqual(r["protective_stop_order_count"], 1)
        self.assertEqual(r["unmatched_or_oversized_stop_order_count"], 0)
        self.assertFalse(r["stop_price_risk_verified"])
        self.assertFalse(r["portfolio_risk_verified"])
    def test_unmatched_and_oversized_stops(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10"}],
                                [{"symbol": "TEST", "qty": "11", "side": "sell", "type": "stop"},
                                 {"symbol": "OTHER", "qty": "1", "side": "sell", "type": "stop"}])
        self.assertEqual(r["unmatched_or_oversized_stop_order_count"], 2)
    def test_wrong_stop_side_rejected(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10"}],
                                [{"symbol": "TEST", "qty": "10", "side": "buy", "type": "stop"}])
        self.assertEqual(r["unmatched_or_oversized_stop_order_count"], 1)
    def test_invalid_fixed_stop_price_is_counted(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10"}],
                                [{"symbol": "TEST", "qty": "10", "side": "sell", "type": "stop", "stop_price": "NaN"}])
        self.assertEqual(r["invalid_fixed_stop_price_count"], 1)
        self.assertFalse(r["stop_price_risk_verified"])
    def test_fixed_stop_direction_conflict(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10", "avg_entry_price": "10"}],
                                [{"symbol": "TEST", "qty": "10", "side": "sell", "type": "stop", "stop_price": "11"}])
        self.assertEqual(r["stop_price_vs_entry_direction_conflicts"], 1)
        self.assertFalse(r["portfolio_risk_verified"])
    def test_trailing_stop_not_assumed_fixed(self):
        r = summarize_inventory([{"symbol": "TEST", "qty": "10"}],
                                [{"symbol": "TEST", "qty": "10", "side": "sell", "type": "trailing_stop", "trail_percent": "2"}])
        self.assertEqual(r["dynamic_trailing_stops_unpriced_count"], 1)
        self.assertFalse(r["stop_price_risk_verified"])
    def test_inventory_malformed_fails(self):
        with self.assertRaises(ValueError):
            summarize_inventory({}, [])

if __name__ == "__main__":
    unittest.main()
