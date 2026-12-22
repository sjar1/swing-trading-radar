import unittest
from unittest.mock import patch
import bot2_trade_quality as q


class Quality(unittest.TestCase):
    def history(self):
        return [(f'2026-01-{i+2:02}',{'symbol':'ABC DEF GHI'.split()[i%3],
                                      'trial':'higher_low'},.5) for i in range(12)]

    def test_shrink_and_support(self):
        result=q.calibrate(self.history(),('pattern',8,0))[('higher_low',)]
        self.assertAlmostEqual(result['score'],6/22)
        self.assertTrue(result['passed'])
        self.assertFalse(q.calibrate(self.history(),('pattern',20,0))[('higher_low',)]['passed'])

    def test_symbol_dependence(self):
        history=self.history()
        history=[(d,c,1 if c['symbol']=='ABC' else -.25) for d,c,_ in history]
        self.assertFalse(q.calibrate(history,('pattern',8,0))[('higher_low',)]['passed'])

    def test_day_dependence(self):
        history=[(d,c,5 if i==0 else -.1) for i,(d,c,_) in enumerate(self.history())]
        self.assertFalse(q.calibrate(history,('pattern',8,0))[('higher_low',)]['passed'])

    def test_clock_uses_exchange_timezone(self):
        c={'decision':'2026-12-21T15:59:00+00:00'}
        self.assertEqual(q.feature(c,'clock'),('baseline',0))
        c['decision']='2026-12-21T16:00:00+00:00'
        self.assertEqual(q.feature(c,'clock'),('baseline',1))

    def test_missing_charged_stop_risk(self):
        c=dict(entry=10,stop=9,cost=.02,qty=5,decision='2026-01-02T10:00:00-05:00')
        def book(day,labels,unresolved):
            unresolved.append(c)
            return dict(closed=[])
        with patch.object(q,'pool',return_value={}),patch.object(q.s.f,'portfolio',side_effect=book):
            self.assertEqual(q.shadow({'2026-01-02':{}}),[('2026-01-02',c,-1)])

    def test_zero_trade_is_not_pass(self):
        self.assertFalse(q.passes({'completed':0},{'completed':1}))

    def test_no_implicit_model(self):
        with self.assertRaisesRegex(ValueError,'Frozen'):
            q.evaluate({},('pattern',8,0))


if __name__=='__main__':
    unittest.main()
