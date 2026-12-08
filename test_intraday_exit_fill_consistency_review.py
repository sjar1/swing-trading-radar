import unittest
from intraday_exit_fill_consistency_review import review,ExitFillConsistencyBlocked,PAPER
class ExitFillConsistencyTests(unittest.TestCase):
    def setUp(self):
        self.order={"id":"exit-1","client_order_id":"intraday-exit-1","symbol":"AAPL","order_class":"simple","status":"filled","qty":"1","filled_qty":"1"}
        self.fills=[{"id":"fill-1","order_id":"exit-1","symbol":"AAPL","side":"sell","qty":"1"}]
        self.positions=[]
        self.opens=[]
    def get(self,path):
        if path=="/v2/orders/exit-1":return self.order
        if path=="/v2/orders?status=open&limit=500&nested=true":return self.opens
        if path=="/v2/positions":return self.positions
        raise AssertionError(path)
    def run_review(self,**changes):
        kw=dict(get=self.get,broker_base=PAPER,account_verified=True,symbol="AAPL",
                entry_qty="1",owned_exit_order_ids=["exit-1"],
                expected_client_order_ids={"exit-1":"intraday-exit-1"},
                expected_open_qty="0",observed_fills=self.fills)
        kw.update(changes)
        return review(**kw)
    def test_consistent_bounded_snapshot_not_certified_flat(self):
        r=self.run_review()
        self.assertTrue(r["bounded_snapshot_zero_qty"])
        self.assertFalse(r["position_flat_verified"])
        self.assertFalse(r["complete_fill_history_verified"])
    def test_no_writes(self):
        r=self.run_review();self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
    def test_no_retries(self):
        r=self.run_review();self.assertFalse(r["retry_cancel"] or r["retry_close"])
    def test_account_not_certified(self):self.assertFalse(self.run_review()["account_exclusive_use_verified"])
    def test_paper_only(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(broker_base="https://api.alpaca.markets")
    def test_account_required(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(account_verified=False)
    def test_fills_required(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[])
    def test_duplicate_fill(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=self.fills*2)
    def test_foreign_order_fill(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[{**self.fills[0],"order_id":"foreign"}])
    def test_wrong_side(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[{**self.fills[0],"side":"buy"}])
    def test_wrong_symbol(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[{**self.fills[0],"symbol":"MSFT"}])
    def test_negative_fill(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[{**self.fills[0],"qty":"-1"}])
    def test_nan_fill(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(observed_fills=[{**self.fills[0],"qty":"NaN"}])
    def test_mismatch_position(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(expected_open_qty="1")
    def test_order_cumulative_mismatch(self):
        self.order["filled_qty"]="0"
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review()
    def test_open_order_blocked(self):
        self.opens=[{"id":"exit-1","symbol":"AAPL"}]
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review()
    def test_position_snapshot_mismatch(self):
        self.positions=[{"symbol":"AAPL","side":"long","qty":"1"}]
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review()
    def test_broker_timeout(self):
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review(get=lambda _: (_ for _ in ()).throw(TimeoutError()))
    def test_nonterminal_order(self):
        self.order["status"]="new"
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review()
    def test_identity_mismatch(self):
        self.order["client_order_id"]="intraday-other"
        with self.assertRaises(ExitFillConsistencyBlocked):self.run_review()
if __name__=="__main__":unittest.main()
