"""Offline fail-closed single PAPER order preflight tests."""
import unittest
from intraday_paper_single_order_preflight import inspect,PreflightBlocked

ACCOUNT={"id":"uuid-1","account_number":"paper-number","status":"ACTIVE",
         "trading_blocked":False,"account_blocked":False}

def reader(*,account=None,positions=None,orders=None):
    def get(path):
        if path=="/v2/account":return (account or ACCOUNT).copy()
        if path=="/v2/positions":return [] if positions is None else positions
        if path=="/v2/orders?status=open&limit=500&nested=true":
            return [] if orders is None else orders
        raise AssertionError("unexpected path")
    return get

class PreflightTests(unittest.TestCase):
    def test_empty_paper_account_is_diagnostic_only(self):
        result=inspect(get=reader(),expected_account_id="paper-number")
        self.assertEqual(result["status"],"READ_ONLY_PREFLIGHT_PASSED")
        self.assertFalse(result["execution_enabled"])
        self.assertFalse(result["account_isolated_certified"])
        self.assertFalse(result["flatten_executor_verified"])
        self.assertEqual(result["broker_writes"],0)
    def test_uuid_identity_accepted(self):
        self.assertTrue(inspect(get=reader(),expected_account_id="uuid-1")["account_identity_verified"])
    def test_identity_mismatch_blocks(self):
        with self.assertRaisesRegex(PreflightBlocked,"account_identity_mismatch"):
            inspect(get=reader(),expected_account_id="other")
    def test_positions_block(self):
        with self.assertRaisesRegex(PreflightBlocked,"account_not_empty"):
            inspect(get=reader(positions=[{"symbol":"F"}]),expected_account_id="uuid-1")
    def test_open_orders_block(self):
        with self.assertRaisesRegex(PreflightBlocked,"account_not_empty"):
            inspect(get=reader(orders=[{"id":"one"}]),expected_account_id="uuid-1")
    def test_incomplete_page_blocks(self):
        with self.assertRaisesRegex(PreflightBlocked,"incomplete_broker_snapshot"):
            inspect(get=reader(orders=[{"id":str(i)} for i in range(500)]),expected_account_id="uuid-1")
    def test_blocked_account(self):
        with self.assertRaisesRegex(PreflightBlocked,"account_not_active"):
            inspect(get=reader(account={**ACCOUNT,"trading_blocked":True}),expected_account_id="uuid-1")
    def test_read_failure_blocks(self):
        def get(path):
            if path=="/v2/account":return ACCOUNT
            raise OSError("offline")
        with self.assertRaisesRegex(PreflightBlocked,"broker_read_ambiguous"):
            inspect(get=get,expected_account_id="uuid-1")
    def test_duplicate_order_ids_block(self):
        with self.assertRaisesRegex(PreflightBlocked,"duplicate_open_orders"):
            inspect(get=reader(orders=[{"id":"one"},{"id":"one"}]),expected_account_id="uuid-1")

if __name__=="__main__":unittest.main()
