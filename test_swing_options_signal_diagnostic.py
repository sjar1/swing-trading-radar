import unittest
from datetime import datetime, timezone, timedelta
from swing_options_signal_diagnostic import signal_diagnostic

class TestSignalDiagnostic(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
    def test_fresh_qualified_is_still_not_options_approval(self):
        p={"generated_at":self.now.isoformat(),"signals":[{"qualified":True,"strategy":"momentum"}]}
        r=signal_diagnostic(p,self.now)
        self.assertTrue(r["signals_timestamp_recent_24h"])
        self.assertEqual(r["qualified_directional_stock_signals_count"],1)
        self.assertFalse(r["strategy_signal_verified"])
    def test_stale_fails_freshness(self):
        r=signal_diagnostic({"generated_at":(self.now-timedelta(days=2)).isoformat(),"signals":[]},self.now)
        self.assertFalse(r["signals_timestamp_recent_24h"])
    def test_future_timestamp_not_fresh(self):
        r=signal_diagnostic({"generated_at":(self.now+timedelta(minutes=5)).isoformat(),"signals":[]},self.now)
        self.assertFalse(r["signals_timestamp_recent_24h"])
    def test_watch_not_qualified(self):
        r=signal_diagnostic({"generated_at":self.now.isoformat(),"signals":[{"qualified":True,"strategy":"watch"}]},self.now)
        self.assertEqual(r["qualified_directional_stock_signals_count"],0)
    def test_malformed_signals_rejected(self):
        with self.assertRaises(ValueError):
            signal_diagnostic({"signals":[None]},self.now)

if __name__=="__main__":
    unittest.main()
