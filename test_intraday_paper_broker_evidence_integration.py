import unittest
from intraday_paper_broker_evidence_integration import inspect,EvidenceBlocked
A={"id":"paper-1","status":"ACTIVE","trading_blocked":False,"account_blocked":False}
O={"id":"o1","client_order_id":"intraday-1","symbol":"AAPL"}
F={"id":"f1","order_id":"o1","symbol":"AAPL","side":"buy","qty":"1"}
def run(*,account=A,orders=None,history_orders=None,positions=None,fills=None,**overrides):
    calls=[]
    def get(path):
        calls.append(path)
        if path=="/v2/account":return account
        if path.startswith("/v2/orders?"):\n            if "status=open" in path:return [] if orders is None else orders\n            if "status=all" in path:return [] if history_orders is None else history_orders\n            raise AssertionError("unexpected_order_query")
        if path=="/v2/positions":return [] if positions is None else positions
        if path.startswith("/v2/account/activities/FILL?"):return [] if fills is None else fills
        raise AssertionError(path)
    kw=dict(get=get,expected_account_id="paper-1",after="2026-11-01",until="2026-11-08")
    kw.update(overrides)
    return calls,inspect(**kw)
class BrokerEvidenceIntegrationTests(unittest.TestCase):
    def test_empty_account_not_certified(self):
        _,r=run()
        self.assertTrue(r["account_identity_verified"])
        self.assertFalse(r["account_exclusive_use_verified"])
        self.assertFalse(r["safe_to_trade"])
    def test_bounded_fills(self):
        _,r=run(orders=[O],fills=[F])
        self.assertEqual(r["fill_events_in_window"],1)
        self.assertFalse(r["account_history_complete"])
    def test_history_does_not_reuse_open_orders(self):\n        _,r=run(orders=[O])\n        self.assertEqual(r["open_orders"],1)\n        self.assertEqual(r["historical_orders_in_window"],0)\n        self.assertFalse(r["account_history_complete"])\n    def test_historical_order_count(self):\n        _,r=run(history_orders=[{**O,"status":"filled"}])\n        self.assertEqual(r["historical_orders_in_window"],1)\n        self.assertEqual(r["open_orders"],0)\n    def test_invalid_historical_order_blocks(self):\n        with self.assertRaisesRegex(EvidenceBlocked,"order_history_unverified"):\n            run(history_orders=[O])\n    def test_foreign_open_order_count(self):
        _,r=run(orders=[O,{**O,"id":"o2","client_order_id":"swing-2"}])
        self.assertEqual(r["open_non_intraday_client_ids"],1)
    def test_no_write_calls(self):
        calls,r=run()
        self.assertTrue(all(x.startswith("/v2/") for x in calls))
        self.assertEqual(r["broker_writes"],0)
    def test_account_mismatch(self):
        with self.assertRaises(EvidenceBlocked):run(expected_account_id="other")
    def test_account_blocked(self):
        with self.assertRaises(EvidenceBlocked):run(account={**A,"trading_blocked":True})
    def test_missing_status_flags(self):
        with self.assertRaises(EvidenceBlocked):run(account={"id":"paper-1","status":"ACTIVE"})
    def test_invalid_orders(self):
        with self.assertRaises(EvidenceBlocked):run(orders=[{"id":"x"}])
    def test_duplicate_orders(self):
        with self.assertRaises(EvidenceBlocked):run(orders=[O,O])
    def test_invalid_position(self):
        with self.assertRaises(EvidenceBlocked):run(positions=[{}])
    def test_duplicate_fill(self):
        with self.assertRaises(EvidenceBlocked):run(fills=[F,F])
    def test_invalid_fill_qty(self):
        with self.assertRaises(EvidenceBlocked):run(fills=[{**F,"qty":"NaN"}])
    def test_invalid_fill_side(self):
        with self.assertRaises(EvidenceBlocked):run(fills=[{**F,"side":"short"}])
    def test_invalid_window(self):
        with self.assertRaises(EvidenceBlocked):run(after="2026-11-08",until="2026-11-01")
    def test_invalid_page_size(self):
        with self.assertRaises(EvidenceBlocked):run(page_size=101)
    def test_invalid_max_pages(self):
        with self.assertRaises(EvidenceBlocked):run(max_pages=0)
    def test_page_limit(self):
        with self.assertRaisesRegex(EvidenceBlocked,"fill_pagination_limit"):run(fills=[F],page_size=1,max_pages=1)
    def test_reader_failure(self):
        with self.assertRaisesRegex(EvidenceBlocked,"broker_snapshot_failed"):run(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
if __name__=="__main__":unittest.main()
