import unittest
from datetime import datetime,timedelta,timezone
from swing_options_liquidity_probe import inspect_sample

class TestLiquidityTimestampSafety(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,2,15,tzinfo=timezone.utc)
        self.c={"open_interest":500}
        self.s={"latestQuote":{"bp":0.49,"ap":0.51,"t":self.now.isoformat()},"dailyBar":{"v":50}}
    def check(self):
        return inspect_sample(self.c,self.s,self.now)
    def test_aware_quote_eligible(self):
        self.assertTrue(self.check()["eligible_for_further_review"])
    def test_naive_quote_fails_closed(self):
        self.s["latestQuote"]["t"]="2026-12-02T15:00:00"
        r=self.check()
        self.assertFalse(r["eligible_for_further_review"])
        self.assertIn("stale_quote",r["reasons"])
    def test_naive_now_fails_closed(self):
        r=inspect_sample(self.c,self.s,datetime(2026,12,2,15))
        self.assertFalse(r["eligible_for_further_review"])
    def test_missing_now_fails_closed(self):
        self.assertFalse(inspect_sample(self.c,self.s,None)["eligible_for_further_review"])
    def test_invalid_now_fails_closed(self):
        self.assertFalse(inspect_sample(self.c,self.s,"2026-12-02")["eligible_for_further_review"])
    def test_future_quote_fails_closed(self):
        self.s["latestQuote"]["t"]=(self.now+timedelta(seconds=1)).isoformat()
        self.assertIn("stale_quote",self.check()["reasons"])
    def test_old_quote_fails_closed(self):
        self.s["latestQuote"]["t"]=(self.now-timedelta(hours=1)).isoformat()
        self.assertIn("stale_quote",self.check()["reasons"])
    def test_offset_quote_same_instant(self):
        self.s["latestQuote"]["t"]=self.now.astimezone(timezone(timedelta(hours=-5))).isoformat()
        self.assertTrue(self.check()["eligible_for_further_review"])
    def test_zulu_timestamp(self):
        self.s["latestQuote"]["t"]=self.now.isoformat().replace("+00:00","Z")
        self.assertTrue(self.check()["eligible_for_further_review"])
    def test_bad_timestamp(self):
        self.s["latestQuote"]["t"]="not a timestamp"
        self.assertIn("missing_quote_timestamp",self.check()["reasons"])
    def test_missing_timestamp(self):
        del self.s["latestQuote"]["t"]
        self.assertIn("missing_quote_timestamp",self.check()["reasons"])
    def test_null_timestamp(self):
        self.s["latestQuote"]["t"]=None
        self.assertIn("missing_quote_timestamp",self.check()["reasons"])
    def test_missing_snapshot(self):
        self.assertFalse(inspect_sample(self.c,None,self.now)["eligible_for_further_review"])
    def test_missing_contract(self):
        self.assertFalse(inspect_sample(None,self.s,self.now)["eligible_for_further_review"])
    def test_missing_bid(self):
        del self.s["latestQuote"]["bp"]
        self.assertIn("invalid_bid_ask",self.check()["reasons"])
    def test_missing_ask(self):
        del self.s["latestQuote"]["ap"]
        self.assertIn("invalid_bid_ask",self.check()["reasons"])
    def test_crossed_market(self):
        self.s["latestQuote"]["bp"]=0.6
        self.assertIn("invalid_bid_ask",self.check()["reasons"])
    def test_zero_bid(self):
        self.s["latestQuote"]["bp"]=0
        self.assertIn("invalid_bid_ask",self.check()["reasons"])
    def test_zero_ask(self):
        self.s["latestQuote"]["ap"]=0
        self.assertIn("invalid_bid_ask",self.check()["reasons"])
    def test_bad_volume(self):
        self.s["dailyBar"]["v"]=True
        self.assertIn("volume_unverified_or_low",self.check()["reasons"])

if __name__=="__main__":unittest.main()
