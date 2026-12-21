from datetime import timedelta
import unittest
import bot2_frequency as f
from bot2_live import QuoteWindows
from bot2_stream_review import report
from test_bot2_expansion import T,M


class Frequency(unittest.TestCase):
    def setUp(self):
        self.c=dict(symbol='X',signal='qualified',trial='higher_low',entry=10,stop=9.8,cost=.02,
                    bid=9.99,ask=10,decision=T.isoformat(),
                    market=dict(relative=.006,as_of=(T-M).isoformat(),
                    returns=dict(IWM=.003,SPY=.002,QQQ=.004,DIA=.001)))

    def picked(self,arm,stocks=('X',)):
        return f.select(dict(rows=[],trials=[self.c]),stocks,arm)['trials']

    def test_extra(self):
        self.assertFalse(self.picked('reference'))
        self.assertTrue(self.picked('leaders'))
        self.assertFalse(self.picked('coverage',[]))
        self.c['market']['returns']['SPY']=.005
        self.assertTrue(self.picked('coverage',[]))
        self.assertTrue(self.picked('reference'))

    def test_strict(self):
        self.c['market']['returns']['QQQ']=.012
        self.assertFalse(self.picked('leaders'))
        self.c['bid']=9.97
        for arm in f.ARMS:
            self.assertFalse(self.picked(arm))

    def test_future(self):
        self.c['market']['as_of']=T.isoformat()
        with self.assertRaises(ValueError):
            self.picked('both')


class Windows(unittest.TestCase):
    def setUp(self):
        self.w=QuoteWindows(['X','SPY'])
        self.w.start=1
        self.q={'T':'q','S':'X','ap':10,'bp':9.99,'as':10,'bs':10,'t':T.isoformat()}

    def test_partial(self):
        self.w.accept(self.q,1.1,T)
        self.assertEqual(self.w.finish(2.99)['stocks']['expected'],0)
        self.assertEqual(self.w.finish(3)['stocks']['first_valid'],1)
        self.assertEqual(self.w.finish(3)['benchmarks']['absent'],1)

    def test_recovery(self):
        for i in [0,1,2]:
            self.w.accept(dict(self.q,bs=i),1.4+i/10,T)
        self.assertEqual(self.w.finish(5)['stocks'],dict(expected=2,absent=1,invalid_only=0,
                                                        first_valid=0,recovered=1))

    def test_stale_or_future(self):
        for offset in [-1,3]:
            self.w.accept(self.q,1.1,T+timedelta(seconds=offset))
        self.assertEqual(self.w.finish(3)['stocks']['invalid_only'],1)

    def test_missing_legacy(self):
        s=dict(status='subscribed',start=T.isoformat(),symbols=['X','SPY'],missing_quotes=[],
               requested=2,quotes=2)
        r=dict(session='2026-12-21',mode='PAPER_DRY_RUN',orders_submitted=0,iex_stream=s)
        self.assertIsNone(report([r,r])['two_second'])
        self.assertEqual(report([r,r])['streams'],1)
        s['two_second']=self.w.finish(5)
        self.assertEqual(report([r])['two_second']['absent'],2)
        s['two_second']['stocks']['absent']=3
        with self.assertRaises(ValueError):
            report([r])


class Blocks(unittest.TestCase):
    def test_pairs(self):
        dates=list('abcdefg')
        a=f.blocks(dates,[(d,'X',12,1) for d in dates],100)
        self.assertEqual((a['p025'],a['p975']),(70,70))
        b=f.blocks(dates,[('a','Y',1,1),('a','Y',-1,-1)],100)
        self.assertEqual(b['p975'],0)
        self.assertEqual(b['days'],7)
        with self.assertRaises(ValueError):
            f.blocks(dates,[('z','X',1,1)],100)
