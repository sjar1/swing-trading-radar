import unittest
from intraday_paper_bounded_history_reconciliation import reconcile,HistoryReconciliationBlocked,PAPER
class BoundedHistoryTests(unittest.TestCase):
    def setUp(self):
        self.orders=[{"id":"o1","client_order_id":"intraday-1","symbol":"AAPL","side":"buy","status":"filled","qty":"1","filled_qty":"1"}]
        self.fills=[{"id":"f1","order_id":"o1","symbol":"AAPL","side":"buy","qty":"1"}]
        self.calls=[]
    def get(self,path):
        self.calls.append(path)
        if path.startswith("/v2/orders?"):return self.orders
        if path.startswith("/v2/account/activities/FILL?"):return self.fills
        raise AssertionError(path)
    def run_review(self,**changes):
        kw=dict(get=self.get,broker_base=PAPER,account_verified=True,
            after="2026-11-01T00:00:00Z",until="2026-11-08T00:00:00Z",
            owned_client_order_ids=["intraday-1"])
        kw.update(changes)
        return reconcile(**kw)
    def test_bounded_success_not_certification(self):
        r=self.run_review()
        self.assertEqual(r["bounded_fills"],1)
        self.assertFalse(r["all_time_history_complete"])
        self.assertFalse(r["exclusive_account_use_verified"])
    def test_no_writes(self):
        r=self.run_review()
        self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
        self.assertTrue(all(x.startswith(("/v2/orders?","/v2/account/activities/FILL?")) for x in self.calls))
    def test_no_execution(self):self.assertFalse(self.run_review()["execution_enabled"])
    def test_no_attribution(self):self.assertFalse(self.run_review()["position_attribution_certified"])
    def test_live_endpoint(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(broker_base="https://api.alpaca.markets")
    def test_unverified_account(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(account_verified=False)
    def test_foreign_order(self):
        self.orders[0]["client_order_id"]="swing-1"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_missing_owned_order(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(owned_client_order_ids=["intraday-other"])
    def test_foreign_fill(self):
        self.fills[0]["order_id"]="foreign"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_duplicate_fill(self):
        self.fills=self.fills*2
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_fill_qty_mismatch(self):
        self.fills[0]["qty"]="0.5"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_order_overfill(self):
        self.orders[0]["filled_qty"]="2"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_negative_fill(self):
        self.fills[0]["qty"]="-1"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_nan_fill(self):
        self.fills[0]["qty"]="NaN"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_wrong_symbol(self):
        self.fills[0]["symbol"]="MSFT"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_wrong_side(self):
        self.fills[0]["side"]="sell"
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review()
    def test_broker_timeout(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_fill_page_limit(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(page_size=1,max_pages=1)
    def test_invalid_manifest(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(owned_client_order_ids=["swing-1"])
    def test_invalid_window(self):
        with self.assertRaises(HistoryReconciliationBlocked):self.run_review(after="z",until="a")
if __name__=="__main__":unittest.main()
