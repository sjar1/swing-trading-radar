import unittest
from test_bot2_expansion import T,M
import bot2_joint as j


class Joint(unittest.TestCase):
    def setUp(self):
        self.c=dict(decision=T.isoformat(),qty=20,entry=10,stop=9.84,target=10.29,cost=.02,
                    cap_10=dict(net=.39,exit_minute=(T+10*M).isoformat()),
                    cap_20=dict(net=1,exit_minute=(T+20*M).isoformat()),
                    exit_minute=(T+21*M).isoformat(),net=-2)

    def test_after_costs(self):
        self.assertTrue(j.margin(self.c,125,500))
        self.assertFalse(j.margin(self.c,125,501))
        self.assertFalse(j.margin(self.c,126,500))

    def test_delayed_action(self):
        self.assertEqual(j.manage(self.c,'stall')['net'],1)
        self.assertEqual(j.manage(self.c,'bank')['net'],-2)
        self.assertEqual(j.manage(self.c,'fixed10')['net'],.39)
        self.assertEqual(self.c['net'],-2)

    def test_bank(self):
        self.c['cap_10']['net']=.41
        self.assertEqual(j.manage(self.c,'bank')['net'],1)
        self.assertEqual(j.manage(self.c,'stall')['net'],-2)

    def test_stop_before_later_open(self):
        del self.c['cap_20']
        self.c['exit_minute']=(T+15*M).isoformat()
        self.assertEqual(j.manage(self.c,'stall')['net'],-2)

    def test_corrupt_checkpoint(self):
        self.c['cap_20']['exit_minute']=(T+10*M).isoformat()
        with self.assertRaises(ValueError):
            j.manage(self.c,'stall')

    def test_missing_price(self):
        del self.c['cap_10']
        with self.assertRaises(ValueError):
            j.manage(self.c,'bank')

    def test_activity_alone_insufficient(self):
        a=dict(completed=4,active_days=3,net_per_trade=100,stress_per_trade=50)
        self.assertFalse(j.improves(dict(a,completed=6,active_days=4),a))
        self.assertFalse(j.improves(dict(a,net_per_trade=110,stress_per_trade=60),a))
        self.assertTrue(j.improves(dict(a,completed=5,active_days=4,net_per_trade=110,stress_per_trade=60),a))

    def test_future_session(self):
        with self.assertRaises(ValueError):
            j.walk({'2026-12-01':{}},{'2026-12-01':{}},[])
