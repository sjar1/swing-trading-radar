import unittest
from datetime import datetime,timezone,timedelta
from swing_options_batch_quality import snapshot_quality_diagnostic,equity_inventory_quality_diagnostic

class TestBatchQuality(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
        self.contracts=[{"symbol":"SPY1"}]
    def snap(self,bid="1",ask="2",when=None):
        return {"SPY1":{"latestQuote":{"bp":bid,"ap":ask,"t":when or self.now.isoformat()}}}
    def test_good_quote_not_approved(self):
        r=snapshot_quality_diagnostic(self.contracts,self.snap(),self.now)
        self.assertEqual(r["snapshots_invalid_quote_count"],0)
        self.assertFalse(r["all_option_quotes_eligible_for_execution"])
    def test_missing_snapshot(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,{},self.now)["snapshots_missing_count"],1)
    def test_missing_quote(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,{"SPY1":{}},self.now)["snapshots_invalid_quote_count"],1)
    def test_crossed_quote(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap("3","2"),self.now)["snapshots_crossed_quote_count"],1)
    def test_negative_bid(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap("-1","2"),self.now)["snapshots_invalid_quote_count"],1)
    def test_zero_ask(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap("0","0"),self.now)["snapshots_invalid_quote_count"],1)
    def test_stale_quote(self):
        ts=(self.now-timedelta(minutes=5)).isoformat()
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap(when=ts),self.now)["snapshots_stale_or_undated_quote_count"],1)
    def test_future_quote(self):
        ts=(self.now+timedelta(seconds=1)).isoformat()
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap(when=ts),self.now)["snapshots_stale_or_undated_quote_count"],1)
    def test_naive_quote_time(self):
        self.assertEqual(snapshot_quality_diagnostic(self.contracts,self.snap(when="2026-12-02T16:00:00"),self.now)["snapshots_stale_or_undated_quote_count"],1)
    def test_bad_contracts(self):
        with self.assertRaises(ValueError):snapshot_quality_diagnostic([None],{},self.now)
    def test_empty_positions_not_certified(self):
        self.assertFalse(equity_inventory_quality_diagnostic([])["portfolio_risk_verified"])
    def test_valid_position(self):
        r=equity_inventory_quality_diagnostic([{"symbol":"F","qty":"14","avg_entry_price":"12"}])
        self.assertEqual(r["positions_invalid_quantity_count"],0)
    def test_zero_qty(self):
        self.assertEqual(equity_inventory_quality_diagnostic([{"symbol":"F","qty":"0","avg_entry_price":"12"}])["positions_invalid_quantity_count"],1)
    def test_nan_entry(self):
        self.assertEqual(equity_inventory_quality_diagnostic([{"symbol":"F","qty":"1","avg_entry_price":"NaN"}])["positions_invalid_entry_price_count"],1)
    def test_missing_symbol(self):
        self.assertEqual(equity_inventory_quality_diagnostic([{"qty":"1","avg_entry_price":"2"}])["positions_missing_symbol_count"],1)
    def test_duplicate_symbol(self):
        p={"symbol":"F","qty":"1","avg_entry_price":"2"}
        self.assertEqual(equity_inventory_quality_diagnostic([p,p])["positions_duplicate_symbol_count"],1)
    def test_bad_positions(self):
        with self.assertRaises(ValueError):equity_inventory_quality_diagnostic([None])

if __name__=="__main__":unittest.main()
