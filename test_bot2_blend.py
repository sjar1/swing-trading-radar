import unittest
from test_bot2_expansion import T,M
import bot2_blend as b


def row(symbol='A',n=0):
    at=T+n*M
    return dict(symbol=symbol,trial='higher_low',signal='qualified',decision=at.isoformat(),
        entry=10,stop=9.80,target=10.40,bid=9.99,ask=10,cost=.02,qty=20,
        market=dict(as_of=(at-M).isoformat(),relative=.02,breadth=.62,
                    returns=dict(IWM=.004,SPY=.003,DIA=.002,QQQ=.005)),
        context_test=dict(move=-.01,noise=.02),net=7.6,exit_minute=(at+M).isoformat(),outcome='target')


class Blend(unittest.TestCase):
    def setUp(self):
        self.day=dict(rows=[],trials=[row(),row(n=3)])

    def test_crossover(self):
        a=b.combine(self.day,['A'],'blend')['trials']
        self.assertEqual([c['source'] for c in a],['recovery','recovery'])
        self.assertNotIn('source',self.day['trials'][0])
        self.assertEqual(b.combine(self.day,['A'],'breadth')['trials'][0]['source'],'momentum')

    def test_first(self):
        self.day['trials'].reverse()
        out=b.combine(self.day,['A'],'first')
        self.assertEqual(len(out['trials']),1)
        self.assertEqual(out['trials'][0]['decision'],T.isoformat())

    def test_prior_context(self):
        self.day['trials'][0]['market']['as_of']=T.isoformat()
        with self.assertRaises(ValueError):
            b.combine(self.day,['A'],'blend')

    def test_shared_capacity(self):
        names=list('ABCDEF')
        day=dict(rows=[],trials=[row(s) for s in names])
        for c in day['trials'][3:]:
            c.pop('context_test')
        a,_=b.replay({'2026-12-21':day},names,'blend')
        self.assertEqual(a['completed'],5)
        self.assertEqual(a['counts']['capacity'],1)
        self.assertEqual(sum(a['by_stock'].values()),a['stress'])
        self.assertEqual(sum(a['by_strategy'].values()),a['stress'])
        alt,_=b.replay({'2026-12-21':day},names,'blend',exclude='A')
        self.assertEqual(alt['completed'],5)
        self.assertIn('F',alt['by_stock'])

    def test_missing_blocks_repeat(self):
        c=self.day['trials'][0]
        c.pop('net')
        c.pop('exit_minute')
        c['outcome']='missing_update'
        a,_=b.replay({'2026-12-21':self.day},['A'],'blend')
        self.assertEqual(a['completed'],0)
        self.assertEqual(a['missing'],{'missing_update':1})
        self.assertEqual(a['counts']['duplicate'],1)

    def test_empty(self):
        m,_=b.replay({},[],'blend')
        self.assertIsNone(m['net_per_trade'])
