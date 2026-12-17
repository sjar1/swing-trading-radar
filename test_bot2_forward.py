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
            return {s:{t:dict(v=1,h=10,l=10,c=10)} for s in ["A",*f.r.PROXIES]}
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

    def test_older_gap_only(self):
        stamp=self.start+f.timedelta(minutes=30)
        def check(skip):
            bars=[dict(t=(self.start+f.timedelta(minutes=i)).isoformat()) for i in range(31) if i not in skip]
            return f.r.coverage_trial("gapped_recent_signal_window",bars,self.start,stamp)
        self.assertTrue(check({18}))
        self.assertFalse(check({28}))
        self.assertFalse(check({18,19}))

    def test_breakout_requires_two_and_close(self):
        checks=dict(level=10,hold=True,volume=True,finish=False)
        self.assertTrue(f.r.breakout_trial_pass(checks,dict(c=10.01)))
        self.assertFalse(f.r.breakout_trial_pass(checks,dict(c=10)))
        self.assertFalse(f.r.breakout_trial_pass(dict(checks,volume=False),dict(c=11)))

    def test_second_confirmation(self):
        prior = dict(h=10,l=9.98,c=10,v=500)
        first = dict(h=10.06,l=10,c=10.05,v=1000)
        wait = dict(h=10.06,l=10,c=10.04,v=400)
        later = dict(h=10.1,l=10.04,c=10.1,v=600)
        signal = dict(price=10.05,stop=9.95)
        check = f.r.second_confirmation
        bars = [prior]*21+[first,wait]
        self.assertIsNone(check(bars,signal,None))
        self.assertIsNone(check(bars,signal,dict(later,v=100)))
        self.assertIsNone(check(bars[:-1]+[dict(wait,l=9.99)],signal,later))
        with patch.object(f.r,"plan",return_value={"qty":5,"stop_loss":{"stop_price":9.95}}):
            self.assertEqual(check(bars,signal,later)["entry"],10.1)

    def test_patterns(self):
        bars=[dict(c=10,h=10.01,l=9.96,v=100,o=9.98) for i in range(22)]
        bars[-1].update(c=10.1,h=10.11,l=10,v=200)
        self.assertEqual(f.setups(bars,10.04,10.05),["vwap_reclaim","opening_range"])
        bars[-1]["v"]=90
        self.assertFalse(f.setups(bars,10.04,10.05))
        bars[-1]["v"]=200
        bars[-9]["l"]=9.90
        self.assertEqual(f.setups(bars,9.95,None),["higher_low"])

    def test_independent_overlap(self):
        rows={self.start+f.timedelta(minutes=i):dict(t=(self.start+f.timedelta(minutes=i)).isoformat(),
              c=10,h=10.01,l=9.96,v=100,o=9.98) for i in range(23)}
        rows[self.start+f.timedelta(minutes=21)].update(c=10.1,h=10.11,l=10,v=200)
        rows[self.start+f.timedelta(minutes=22)].update(c=10.12,h=10.13,l=10.08)
        batches={}
        counts=f.r.Counter()
        f.independent(self.start,{"A":rows},batches,counts)
        f.independent(self.start,{"A":rows},batches,counts)
        self.assertEqual(counts["overlap"],1)
        self.assertEqual(len(batches[self.start+f.timedelta(minutes=23)]),1)
