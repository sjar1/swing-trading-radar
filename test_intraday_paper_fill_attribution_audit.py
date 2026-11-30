import unittest
from intraday_paper_fill_attribution_audit import inspect,FillAttributionBlocked,PAPER
BUY=dict(id="b1",client_order_id="intraday-buy",symbol="AAPL",side="buy",qty="2",filled_qty="2")
SELL=dict(id="s1",client_order_id="intraday-sell",symbol="AAPL",side="sell",qty="2",filled_qty="1")
BF=dict(event_id="f1",order_id="b1",client_order_id="intraday-buy",symbol="AAPL",side="buy",qty="2")
SF=dict(event_id="f2",order_id="s1",client_order_id="intraday-sell",symbol="AAPL",side="sell",qty="1")
POSITION=dict(symbol="AAPL",side="long",qty="1")
def run(**changes):
    kw=dict(broker_base=PAPER,account_verified=True,window_pages_complete=True,
        owned_orders=[BUY,SELL],fill_events=[BF,SF],positions=[POSITION],expected_symbol="AAPL")
    kw.update(changes)
    return inspect(**kw)
class FillAttributionAuditTests(unittest.TestCase):
    def test_matching_window_never_certifies(self):
        r=run()
        self.assertTrue(r["net_quantity_matches"])
        self.assertFalse(r["position_attribution_certified"])
        self.assertFalse(r["safe_to_trade"])
    def test_mismatch_is_visible_not_certified(self):
        r=run(positions=[])
        self.assertFalse(r["net_quantity_matches"])
    def test_live_endpoint_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(broker_base="https://api.alpaca.markets")
    def test_unverified_account_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(account_verified=False)
    def test_incomplete_window_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(window_pages_complete=False)
    def test_foreign_fill_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[{**BF,"order_id":"other"},SF])
    def test_duplicate_fill_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[BF,BF,SF])
    def test_duplicate_order_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(owned_orders=[BUY,BUY,SELL])
    def test_duplicate_client_identity_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(owned_orders=[BUY,{**SELL,"client_order_id":"intraday-buy"}])
    def test_fill_side_mismatch_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[{**BF,"side":"sell"},SF])
    def test_fill_symbol_mismatch_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[{**BF,"symbol":"MSFT"},SF])
    def test_missing_fill_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[BF])
    def test_overfilled_order_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(owned_orders=[BUY,{**SELL,"filled_qty":"3"}])
    def test_nan_fill_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(fill_events=[{**BF,"qty":"NaN"},SF])
    def test_negative_strategy_delta_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(owned_orders=[{**SELL,"filled_qty":"1"}],fill_events=[SF])
    def test_other_symbol_position_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(positions=[{**POSITION,"symbol":"MSFT"}])
    def test_short_position_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(positions=[{**POSITION,"side":"short"}])
    def test_multiple_positions_blocked(self):
        with self.assertRaises(FillAttributionBlocked):run(positions=[POSITION,POSITION])
    def test_empty_window_not_certified(self):
        r=run(owned_orders=[],fill_events=[],positions=[])
        self.assertFalse(r["account_history_complete"])
        self.assertFalse(r["flat_verified"])
    def test_read_only_report(self):
        r=run()
        self.assertEqual((r["broker_writes"],r["database_writes"]),(0,0))
if __name__=="__main__":unittest.main()
