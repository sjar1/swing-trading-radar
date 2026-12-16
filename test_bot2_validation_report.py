import unittest
from bot2_validation_report import metrics, report


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.c = dict(symbol="ABC", decision="2026-01-02T10:00:00", outcome="target",
                      samples=0, entry=10, stop=9.9, qty=10, net=1)
        self.day = dict(candidates=[self.c], samples_before=0, samples_added=1)
        self.data = dict(version=2, orders_submitted=0, days={"2026-01-02":self.day},
                         checkpoint=dict(through="2026-01-02", history=[1]))

    def test_daily_decline(self):
        days = [(str(i),dict(candidates=[dict(net=v)])) for i,v in enumerate([4,-1,-2,5])]
        self.assertEqual(metrics(days)["drawdown"],300)
        self.assertEqual(metrics(days)["factor"],"3.00")
        self.assertEqual(metrics([])["win"],"—")

    def test_report(self):
        self.assertIn("Original | 1 | 1 | $1.00",report(self.data))

    def test_duplicate(self):
        self.day["candidates"].append(self.c)
        with self.assertRaisesRegex(ValueError,"Duplicate"):
            report(self.data)

    def test_future_history(self):
        self.c["samples"] = 1
        with self.assertRaisesRegex(ValueError,"History"):
            report(self.data)

    def test_trial_risk(self):
        self.c["penny_trial"] = dict(samples=0,qty=10,entry=10.01)
        with self.assertRaisesRegex(ValueError,"risk"):
            report(self.data)

    def test_checkpoint(self):
        self.data["checkpoint"]["through"] = "2026-01-01"
        with self.assertRaisesRegex(ValueError,"checkpoint"):
            report(self.data)

    def test_concentration(self):
        from bot2_validation_report import concentration
        days = [(str(i),dict(candidates=[dict(net=v)])) for i,v in enumerate([3,-1,0])]
        days.append(("empty",dict(candidates=[])))
        self.assertEqual(concentration(days),(3,1,"−$1.00"))
        self.assertEqual(concentration(days[:1]),(1,1,"—"))

    def test_prior_scores_separate_arms_and_days(self):
        from bot2_validation_report import prior_scores
        c = dict(self.c,group=[False,True,False])
        c["penny_trial"] = dict(c,net=-1)
        days = [("day1",dict(candidates=[c,c])),("day2",dict(candidates=[c]))]
        for trial in (False,True):
            rows = list(prior_scores(days,trial))
            self.assertEqual([r[3] for r in rows],[0,0,2])
            self.assertAlmostEqual(rows[-1][-1],(-2 if trial else 2)/22)

    def test_attribution_boundary(self):
        from bot2_validation_report import attribution
        c = dict(self.c,group=[False,True,False],positive=False)
        days = [(str(i).zfill(3),dict(candidates=[c])) for i in range(56)]
        self.assertIn("| Both | $1.00 · 1 | $55.00 · 55 |",attribution(days))

    def test_market_conditions(self):
        from bot2_validation_report import regime_table
        ctx = dict(advancing=3,breadth=.5,relative=.01,volatility=.003,returns={"IWM":.01})
        rows = regime_table([("day", dict(candidates=[dict(self.c,market=ctx),self.c]))])
        for name in ("Unknown","Rising","Combined"):
            self.assertIn(f"| {name} | $1.00 · 1 | 1/1 | $0.90 |",rows)
        self.assertIn("| Falling | — | — | — |",rows)

    def test_timing_and_market_history(self):
        from bot2_validation_report import timing_review
        c = dict(self.c,market={"advancing":1},exit_minute="2026-01-02T10:04:00")
        stop = dict(c,net=-1,outcome="stop")
        late = dict(stop,exit_minute="2026-01-02T10:05:00")
        first = ("a",dict(candidates=[c]*20+[stop]))
        second = ("b",dict(candidates=[late]))
        result = timing_review([first,second])
        self.assertIn("| Base | 1 · −$1.00 | 21 · $19.00 |",result)
        self.assertIn("| Base | 1 | −$1.00 | −$1.10 |",result)

    def test_rolling_cost_and_session_boundary(self):
        from bot2_validation_report import guard_audit
        c = dict(self.c,market={"advancing":1},cost=.02,exit_minute="2026-01-02T10:04:00")
        early = dict(c,net=-1,outcome="stop")
        result = guard_audit([("first",dict(candidates=[c]*20+[early])),
                              ("second",dict(candidates=[early]))],False)
        self.assertEqual(result["Rolling"]["kept"],1)
        self.assertEqual(result["Rolling"]["stress"],-110)
        self.assertEqual(result["Rolling"]["fees"],20)
        self.assertEqual(result["Rolling"]["missed"],20)
        self.assertEqual(result["Rising"]["avoided"],2)
        self.assertEqual(result["Low cost"]["kept"],22)

    def test_rolling_skips_negative_after_costs(self):
        from bot2_validation_report import guard_audit
        c = dict(self.c,market={"advancing":1},cost=.02,net=.05,exit_minute="2026-01-02T10:04:00")
        days = [(str(i),dict(candidates=[c])) for i in range(25)]
        self.assertEqual(guard_audit(days,False)["Rolling"]["kept"],0)

    def test_payoff_cost_boundary(self):
        from bot2_validation_report import payoff_blocks
        c = dict(self.c, target=10.16, cost=.02,gross_r=1)
        c["penny_trial"] = dict(c,entry=10.01)
        days = [("day",dict(candidates=[c]))]
        self.assertEqual(payoff_blocks(days,False)[0]["Payoff"],[(100,10,0,"ABC")])
        self.assertFalse(payoff_blocks(days,True)[0]["Payoff"])

    def test_payoff_delays_learning(self):
        from bot2_validation_report import payoff_blocks
        c = dict(self.c,target=10.2,cost=.02,gross_r=2,market={"advancing":1})
        loss = dict(c,net=-1,gross_r=-1)
        days = [("a",dict(candidates=[c]*21)),("b",dict(candidates=[loss]))]
        self.assertEqual(payoff_blocks(days,False)[0]["Adaptive"],[(-100,10,1,"ABC")])
        self.assertFalse(payoff_blocks(days[:1],False)[0]["Adaptive"])
