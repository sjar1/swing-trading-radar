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
