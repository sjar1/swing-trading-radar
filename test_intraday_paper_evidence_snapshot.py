"""No-network tests for PAPER evidence snapshot collector."""
import unittest
from intraday_paper_evidence_snapshot import collect_paper_snapshot
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked


def transport_for(account="paper-a", positions=None, orders=None):
    positions = [] if positions is None else positions
    orders = [] if orders is None else orders
    calls = []
    def fake(method, url):
        calls.append((method, url))
        if "/v2/account?" in url or url.endswith("/v2/account"):
            return {"id": account, "account_number": "123"}
        if "/v2/orders?" in url:
            return orders
        if url.endswith("/v2/positions"):
            return positions
        raise AssertionError("unexpected_url")
    return fake, calls


class PaperSnapshotTests(unittest.TestCase):
    def test_snapshot_is_evidence_only(self):
        transport, calls = transport_for(positions=[{"symbol": "F"}])
        result = collect_paper_snapshot(transport, "paper-a")
        self.assertTrue(result["account_identity_verified"])
        self.assertTrue(result["order_pages_complete"])
        self.assertEqual(result["position_count"], 1)
        for flag in ("fills_reconciled", "lifetime_history_verified", "protective_exits_verified", "certified", "entry_permitted", "execution_enabled"):
            self.assertFalse(result[flag])
        self.assertEqual([method for method, _ in calls], ["GET", "GET", "GET"])

    def test_wrong_account_blocks_before_orders(self):
        transport, calls = transport_for()
        with self.assertRaises(PaperReadOnlyBlocked):
            collect_paper_snapshot(transport, "other-account")
        self.assertEqual(len(calls), 1)

    def test_incomplete_order_pages_block_positions(self):
        transport, calls = transport_for(orders=[{"id": f"o{i}", "submitted_at": f"2026-12-01T00:00:{i:02d}Z"} for i in range(100)])
        with self.assertRaises(PaperReadOnlyBlocked):
            collect_paper_snapshot(transport, "paper-a", max_order_pages=1)
        self.assertEqual(len(calls), 2)

    def test_invalid_and_duplicate_positions_block(self):
        for positions in ([{"symbol": "F"}, {"symbol": "F"}], [{"qty": "1"}]):
            transport, _ = transport_for(positions=positions)
            with self.assertRaises(PaperReadOnlyBlocked):
                collect_paper_snapshot(transport, "paper-a")

    def test_missing_expected_identity_blocks_without_requests(self):
        transport, calls = transport_for()
        with self.assertRaises(PaperReadOnlyBlocked):
            collect_paper_snapshot(transport, "")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
