import unittest
from intraday_paper_cross_evidence_review import review,CrossEvidenceBlocked,PAPER
class CrossEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.orders=[{"id":"broker-1","client_order_id":"intraday-1","symbol":"AAPL","side":"buy","qty":"1","filled_qty":"1"}]
        self.fills=[{"event_id":"fill-1","order_id":"broker-1","client_order_id":"intraday-1","symbol":"AAPL","side":"buy","qty":"1"}]
        self.positions=[{"symbol":"AAPL","side":"long","qty":"1"}]
        self.open_orders=[]
        self.account={"id":"paper-account-1","status":"ACTIVE","trading_blocked":False,"account_blocked":False}
    def get(self,path):
        return {"/v2/account":self.account,"/v2/orders?status=open&limit=500&nested=true":self.open_orders,"/v2/positions":self.positions}[path]
    def run_review(self,**changes):
        kw=dict(get=self.get,broker_base=PAPER,expected_account_id="paper-account-1",
                owned_client_order_ids=["intraday-1"],owned_order_ids=["broker-1"],
                owned_symbols=["AAPL"],window_pages_complete=True,
                owned_orders=self.orders,fill_events=self.fills,
                positions=self.positions,expected_symbol="AAPL")
        kw.update(changes)
        return review(**kw)
    def test_consistent_is_not_certified(self):
        r=self.run_review()
        self.assertTrue(r["bounded_window_quantity_consistent"])
        self.assertFalse(r["account_exclusive_use_verified"])
        self.assertFalse(r["position_attribution_certified"])
    def test_no_writes(self):
        r=self.run_review()
        self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
    def test_no_trading(self):self.assertFalse(self.run_review()["execution_enabled"])
    def test_no_auto_trading(self):self.assertFalse(self.run_review()["automatic_trading_enabled"])
    def test_history_incomplete(self):self.assertFalse(self.run_review()["complete_broker_order_history"])
    def test_fills_incomplete(self):self.assertFalse(self.run_review()["complete_fill_attribution"])
    def test_wrong_account(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(expected_account_id="other")
    def test_live_endpoint(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(broker_base="https://api.alpaca.markets")
    def test_unverified_window(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(window_pages_complete=False)
    def test_foreign_order(self):
        self.open_orders=[{"id":"foreign","client_order_id":"other","symbol":"AAPL"}]
        with self.assertRaises(CrossEvidenceBlocked):self.run_review()
    def test_foreign_position(self):
        self.positions=[{"symbol":"MSFT","side":"long","qty":"1"}]
        with self.assertRaises(CrossEvidenceBlocked):self.run_review()
    def test_wrong_qty(self):
        self.positions=[{"symbol":"AAPL","side":"long","qty":"2"}]
        with self.assertRaises(CrossEvidenceBlocked):self.run_review()
    def test_missing_fill(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(fill_events=[])
    def test_duplicate_fill(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(fill_events=self.fills*2)
    def test_foreign_fill(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(fill_events=[{**self.fills[0],"order_id":"other"}])
    def test_manifest_mismatch(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(owned_order_ids=["other"])
    def test_symbol_manifest_mismatch(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(owned_symbols=["MSFT"])
    def test_broker_timeout(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_blocked_account(self):
        self.account["trading_blocked"]=True
        with self.assertRaises(CrossEvidenceBlocked):self.run_review()
    def test_missing_reader(self):
        with self.assertRaises(CrossEvidenceBlocked):self.run_review(get=None)
if __name__=="__main__":unittest.main()
