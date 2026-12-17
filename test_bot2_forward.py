import unittest
from unittest.mock import patch
import bot2_forward as f


class Forward(unittest.TestCase):
    def setUp(self):
        self.start=f.datetime(2026,12,18,9,30,tzinfo=f.r.NY)
        self.history=[list(x) for x in f.SEED]

    def test_block(self):
        with patch.dict(f.os.environ,INTRADAY_PAPER_ORDERS="1"):
            with self.assertRaises(ValueError):
                f.run(self.start)

    def test_latency(self):
        self.assertEqual(f.observe(self.start,self.start,"sip",self.history)["status"],"waiting")

    def test_cutoff_and_learning(self):
        t=self.start+f.timedelta(hours=1)
        market=dict(advancing=4,returns={"IWM":.01},breadth=.6,relative=.1,volatility=.001)
        def data(*args):
            return {s:{t:1} for s in ["A",*f.r.PROXIES]}
        def candidates(*args):
            return {t:[dict(symbol="A",entry=10,stop=9.9,target=10.2,qty=10)]}
        with patch.object(f,"bars",side_effect=data) as fetch, patch.object(f.r,"opportunities",side_effect=candidates), patch.object(f.r,"decision_context",return_value=market), patch.object(f.r,"quote_pair",return_value=({"bp":9.99,"ap":10},None,"ok")), patch.object(f.r,"shadow_result",return_value=dict(outcome="target",gross_r=2,net=1.8)):
            f.observe(self.start,t+f.timedelta(minutes=22),"sip",self.history)
            self.assertEqual(fetch.call_args.args[1],t+f.timedelta(minutes=1))
            self.assertEqual(self.history[1][0],60)
            day=f.observe(self.start,t+f.timedelta(hours=7),"sip",self.history)
            self.assertEqual(day["rows"][0]["history_count"],60)
            self.assertEqual(day["rows"][0]["signal"],"qualified")
            self.assertEqual(self.history[1][0],61)
