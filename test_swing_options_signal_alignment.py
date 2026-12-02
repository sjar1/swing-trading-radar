import unittest
from datetime import datetime,timezone,timedelta
from swing_options_signal_alignment import signal_underlying_alignment

class TestSignalAlignment(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
    def payload(self,entries,ts=None):
        return {"generated_at":ts or self.now.isoformat(),"signals":entries}
    def test_no_underlying_match(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"AAPL","qualified":True,"strategy":"momentum"}]),"SPY",self.now)
        self.assertEqual(r["qualified_matching_underlying_stock_signals_count"],0)
    def test_matching_qualified_still_not_options_approval(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"SPY","qualified":True,"strategy":"momentum"}]),"SPY",self.now)
        self.assertEqual(r["qualified_matching_underlying_stock_signals_count"],1)
        self.assertFalse(r["option_contract_signal_mapping_verified"])
    def test_watch_not_qualified(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"SPY","qualified":True,"strategy":"watch"}]),"SPY",self.now)
        self.assertEqual(r["qualified_matching_underlying_stock_signals_count"],0)
    def test_false_qualified_not_counted(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"SPY","qualified":False,"strategy":"breakout"}]),"SPY",self.now)
        self.assertEqual(r["qualified_matching_underlying_stock_signals_count"],0)
    def test_stale_zeroes_qualified(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"SPY","qualified":True,"strategy":"momentum"}],(self.now-timedelta(days=2)).isoformat()),"SPY",self.now)
        self.assertEqual(r["qualified_matching_underlying_stock_signals_count"],0)
    def test_future_timestamp_zeroes_qualified(self):
        r=signal_underlying_alignment(self.payload([{"ticker":"SPY","qualified":True,"strategy":"momentum"}],(self.now+timedelta(seconds=1)).isoformat()),"SPY",self.now)
        self.assertFalse(r["signal_underlying_data_recent_24h"])
    def test_bad_entries_fail_closed(self):
        with self.assertRaises(ValueError):
            signal_underlying_alignment({"signals":[None]},"SPY",self.now)
    def test_missing_underlying_rejected(self):
        with self.assertRaises(ValueError):
            signal_underlying_alignment(self.payload([]),"",self.now)

if __name__=="__main__":
    unittest.main()
