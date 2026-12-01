import unittest
from intraday_alpaca_paper_inventory_probe import inspect_paper_inventory
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.env = {"INTRADAY_PAPER_ORDERS": "0",
                    "ALPACA_PAPER_INVENTORY_PROBE": "YES",
                    "ALPACA_PAPER_EXPECTED_ACCOUNT_ID": "paper",
                    "APCA_API_KEY_ID": "fake", "APCA_API_SECRET_KEY": "fake"}
    def fake(self, positions=None, orders=None, account=None):
        calls = []
        def factory(*args):
            def transport(method, url):
                calls.append((method, url))
                if "/v2/account" in url: return account if account is not None else {"id": "paper"}
                if "/v2/positions" in url: return positions if positions is not None else [{"symbol": "F"}]
                if "/v2/orders" in url: return orders if orders is not None else [{"id": "order1"}]
                raise AssertionError("unexpected endpoint")
            return transport
        return factory, calls
    def test_get_only_and_noncertified(self):
        factory, calls = self.fake()
        result = inspect_paper_inventory(self.env, factory)
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(method == "GET" for method, _ in calls))
        self.assertEqual(result["position_count"], 1)
        self.assertFalse(result["order_history_complete"])
        self.assertFalse(result["bot_records_compared"])
        self.assertFalse(result["execution_enabled"])
    def test_requires_opt_in_and_orders_disabled(self):
        for key, value in [("ALPACA_PAPER_INVENTORY_PROBE", "NO"),
                           ("INTRADAY_PAPER_ORDERS", "1"),
                           ("ALPACA_PAPER_EXPECTED_ACCOUNT_ID", "")]:
            with self.assertRaises(PaperReadOnlyBlocked):
                inspect_paper_inventory(dict(self.env, **{key: value}),
                    lambda *args: self.fail("must not construct transport"))
    def test_identity_mismatch_blocks_followup_reads(self):
        factory, calls = self.fake(account={"id": "wrong"})
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "account_identity_mismatch"):
            inspect_paper_inventory(self.env, factory)
        self.assertEqual(len(calls), 1)
    def test_duplicate_position_rejected(self):
        factory, _ = self.fake(positions=[{"symbol": "F"}, {"symbol": "F"}])
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "duplicate_position"):
            inspect_paper_inventory(self.env, factory)
    def test_duplicate_order_rejected(self):
        factory, _ = self.fake(orders=[{"id": "x"}, {"id": "x"}])
        with self.assertRaisesRegex(PaperReadOnlyBlocked, "duplicate_order"):
            inspect_paper_inventory(self.env, factory)


if __name__ == "__main__":
    unittest.main()
