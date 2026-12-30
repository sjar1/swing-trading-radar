import unittest
from datetime import datetime
import swing_events as e


class SwingEvents(unittest.TestCase):
    now = datetime.fromisoformat("2027-01-05T15:00:00Z")

    def test_calendar(self):
        events, cutoff = e.calendar(self.now)
        self.assertEqual(set(events), {"JOLTS", "ISM_manufacturing"})
        self.assertEqual(cutoff.hour, 9)
        self.assertEqual(cutoff.minute, 30)
        self.assertEqual(e.calendar(self.now.replace(day=14))[1].minute, 0)
        self.assertEqual(e.calendar(self.now.replace(day=28))[1].minute, 30)
        self.assertIsNone(e.calendar(self.now.replace(day=6))[1])
        self.assertEqual(e.calendar(self.now.replace(month=7,day=2))[1].utcoffset().total_seconds(), -18000)
        self.assertEqual(e.restriction({}, "A", {}, cutoff, 0), "event_wait_for_fresh_scans")

    def market(self, price, prior=None):
        tickers = list("ABCDEF")
        snaps = {s: {"latestTrade":{"p": price if s in tickers else 101, "t":self.now.isoformat()},
                     "prevDailyBar":{"c":100,"t":"2027-01-04T05:00:00Z"}}
                 for s in tickers+list(e.BENCHMARKS)}
        return e.market_snapshot(snaps,tickers,prior or {},self.now,{s:{"industry":"steel"} for s in tickers})

    def test_strength(self):
        self.assertEqual(self.market(101)["mode"],"healthy")
        self.assertEqual(self.market(98)["mode"],"uncertain")
        self.assertIn("A", self.market(98)["weak_industry"])
        self.assertEqual(e.market_snapshot({},[],{},self.now,{})["mode"],"uncertain")
        prior = {"market_guard":{"indexes":{"SPY":1.5,"QQQ":1.3}}, "generated_at":"2027-01-05T14:58:00Z"}
        self.assertEqual(self.market(101,prior)["mode"],"deteriorating")

    def test_controls(self):
        self.assertIsNone(e.reduced_plan({"qty":39},20))
        self.assertEqual(e.reduced_plan({"qty":40,"risk":10},20),{"qty":20,"risk":5})
        self.assertEqual(e.restriction({}, "A", {}, None, 1),"uncertain_order_limit")
        self.assertIsNone(e.restriction({"mode":"healthy"}, "A", {}, None, 1))
        self.assertEqual(e.restriction({"sectors":{"Energy":-1}}, "A",
                         {"company_check":{"sector":"Energy"}}, None, 0), "weak_sector")
        self.assertTrue(e.restriction({"mode":"deteriorating"}, "A", {}, None, 0))

    def test_company(self):
        watch={"warning_profiles":{"A":{"next_earnings":"2027-01-12"}},
               "news":{"items":{"A":[{"created_at":self.now.isoformat(),
                                      "headline":"Trading halted after FDA rejection and reverse stock split"}]}}}
        c=e.company_check("A",watch,self.now)
        self.assertEqual(set(c["flags"]),{"earnings","halt","FDA","reverse_split"})
        self.assertTrue(e.restriction({}, "A", {"company_check":c}, None, 0))
        self.assertEqual(e.company_check("B",watch,self.now)["news"],"unknown")
