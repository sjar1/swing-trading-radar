import unittest
from datetime import datetime,timezone
from swing_options_signal_feed_quality import signal_feed_quality as audit

class TestSignalFeedQuality(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,16,tzinfo=timezone.utc)
    def s(self,**kw):
        return {**{"ticker":"SPY","date":"2026-12-02","price":600,"strategy":"momentum","qualified":True},**kw}
    def a(self,entries):
        return audit({"signals":entries},"SPY",self.now)
    def test_valid_feed_not_approved(self):
        r=self.a([self.s()])
        self.assertEqual(r["signal_feed_underlying_rows_count"],1)
        self.assertFalse(r["signal_feed_integrity_verified"])
    def test_empty_feed(self):
        self.assertEqual(self.a([])["signal_feed_entries_count"],0)
    def test_duplicate_ticker(self):
        self.assertEqual(self.a([self.s(),self.s()])["signal_feed_duplicate_ticker_count"],1)
    def test_missing_ticker(self):
        self.assertEqual(self.a([self.s(ticker=None)])["signal_feed_missing_ticker_count"],1)
    def test_blank_ticker(self):
        self.assertEqual(self.a([self.s(ticker=" ")])["signal_feed_missing_ticker_count"],1)
    def test_zero_price(self):
        self.assertEqual(self.a([self.s(price=0)])["signal_feed_invalid_price_count"],1)
    def test_negative_price(self):
        self.assertEqual(self.a([self.s(price=-1)])["signal_feed_invalid_price_count"],1)
    def test_nan_price(self):
        self.assertEqual(self.a([self.s(price="NaN")])["signal_feed_invalid_price_count"],1)
    def test_missing_price(self):
        self.assertEqual(self.a([self.s(price=None)])["signal_feed_invalid_price_count"],1)
    def test_invalid_date(self):
        self.assertEqual(self.a([self.s(date="yesterday")])["signal_feed_invalid_date_count"],1)
    def test_missing_date(self):
        self.assertEqual(self.a([self.s(date=None)])["signal_feed_invalid_date_count"],1)
    def test_future_date(self):
        self.assertEqual(self.a([self.s(date="2026-12-03")])["signal_feed_future_date_count"],1)
    def test_unknown_qualified_strategy(self):
        self.assertEqual(self.a([self.s(strategy="watch")])["signal_feed_qualified_unknown_strategy_count"],1)
    def test_unqualified_watch_not_unknown(self):
        self.assertEqual(self.a([self.s(strategy="watch",qualified=False)])["signal_feed_qualified_unknown_strategy_count"],0)
    def test_nonmatching_ticker(self):
        self.assertEqual(self.a([self.s(ticker="AAPL")])["signal_feed_underlying_rows_count"],0)
    def test_missing_entries_rejected(self):
        with self.assertRaises(ValueError):audit({},"SPY",self.now)
    def test_bad_entry_rejected(self):
        with self.assertRaises(ValueError):self.a([None])
    def test_naive_now_rejected(self):
        with self.assertRaises(ValueError):audit({"signals":[]},"SPY",datetime(2026,12,2))
    def test_missing_underlying_rejected(self):
        with self.assertRaises(ValueError):audit({"signals":[]},"",self.now)
    def test_mixed_feed_counts(self):
        r=self.a([self.s(),self.s(ticker="AAPL",price=0,date="2026-12-03")])
        self.assertEqual(r["signal_feed_entries_count"],2)
        self.assertEqual(r["signal_feed_invalid_price_count"],1)
        self.assertEqual(r["signal_feed_future_date_count"],1)

if __name__=="__main__":unittest.main()
