import unittest
from datetime import datetime,timezone,timedelta
from swing_options_market_clock import market_clock_diagnostic

class TestMarketClock(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
    def test_fresh_open_clock_not_options_approval(self):
        r=market_clock_diagnostic({"timestamp":self.now.isoformat(),"is_open":True},self.now)
        self.assertTrue(r["market_session_verified"])
        self.assertFalse(r["options_market_session_verified"])
        self.assertFalse(r["execution_ready"])
    def test_closed_clock_is_valid_status(self):
        r=market_clock_diagnostic({"timestamp":self.now.isoformat(),"is_open":False},self.now)
        self.assertTrue(r["market_clock_reports_closed"])
        self.assertTrue(r["market_session_verified"])
    def test_stale_rejected(self):
        r=market_clock_diagnostic({"timestamp":(self.now-timedelta(minutes=3)).isoformat(),"is_open":True},self.now)
        self.assertFalse(r["market_session_verified"])
    def test_future_rejected(self):
        r=market_clock_diagnostic({"timestamp":(self.now+timedelta(seconds=1)).isoformat(),"is_open":True},self.now)
        self.assertFalse(r["market_session_verified"])
    def test_missing_boolean_rejected(self):
        r=market_clock_diagnostic({"timestamp":self.now.isoformat(),"is_open":"true"},self.now)
        self.assertFalse(r["market_session_verified"])
    def test_naive_timestamp_rejected(self):
        r=market_clock_diagnostic({"timestamp":"2026-12-02T16:00:00","is_open":True},self.now)
        self.assertFalse(r["market_session_verified"])
    def test_bad_payload_fails_closed(self):
        with self.assertRaises(ValueError):
            market_clock_diagnostic(None,self.now)

if __name__=="__main__":
    unittest.main()
