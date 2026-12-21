import unittest
from unittest.mock import patch
from test_bot2_expansion import T,M,bar,PRE
import bot2_bridge as b


class Bridge(unittest.TestCase):
    def test_indicators(self):
        rising=[bar(10+i*.05,10+i*.05) for i in range(41)]
        self.assertIsNone(b.directional(rising[:27]))
        self.assertEqual(b.directional(rising)['adx'],100)
        self.assertEqual(b.directional(rising[::-1])['plus'],0)
        self.assertTrue(b.compression([bar()]*40+[bar(11)]))
        self.assertFalse(b.compression([bar()]*41))

    def test_quality(self):
        p={'A':[[10000]*78]*14}
        d={'A':{T:bar(v=20000)}}
        q=b.quality(d,T,p)
        self.assertTrue(q)
        d['A'][T+5*M]=bar(v=9999999)
        self.assertEqual(q,b.quality(d,T,p))

    def test_quote_age(self):
        q=dict(PRE,t=(T-M).isoformat())
        with patch.object(b.x.r,'quote_pair',return_value=(q,None,'ok')):
            self.assertIsNone(b.prior_mid('DIA',T,'iex'))
            q['t']=(T-b.timedelta(seconds=2)).isoformat()
            self.assertAlmostEqual(b.prior_mid('DIA',T,'iex'),10.195)

    def test_recovery(self):
        names=list(b.P)+list('ABCDEFGH')
        data={s:{T+i*5*M:bar(10.1+i*.001,10.1+i*.001,20000)
                 for i in range(5)} for s in names}
        data['A'][T+20*M]=bar(10.2,10.1,20000)
        del data['DIA'][T+20*M]
        minutes={s:{T+i*M:bar() for i in range(31)} for s in names}
        del minutes['A'][T+21*M]
        minutes['A'][T+25*M]=bar(10.2,10.2)
        minutes['A'][T+26*M]=bar(11.2,10.2)
        with patch.object(b,'prior_mid',side_effect=[10,10.01]),patch.object(
                b,'quote_window',return_value=(PRE,PRE,'ok',PRE)):
            out=b.evaluate(data,minutes,{'A':[[10000]*78]*14},['A'],
                           {s:'sector' for s in names},T,T+29*M,T+345*M,T+360*M,'iex')
        m=out['models']
        self.assertEqual(m['native']['signals'],1)
        self.assertEqual(len(m['native']['trades']),1)
        self.assertEqual(m['complete_minutes']['signals'],0)
        self.assertEqual(m['quote_free']['signals'],0)
        self.assertEqual(m['sector']['signals'],1)

    def test_rotation(self):
        import bot2_live
        w={str(i):i for i in range(50)}
        windows=[bot2_live.select(w,i) for i in range(9)]
        self.assertEqual(set.union(*map(set,windows)),set(w)|set(b.P))
        self.assertTrue(all(len(set(a))==10 for a in windows))

    def test_coarse_exit(self):
        c=dict(decision=T.isoformat(),qty=10,cost=.02,stop=10,entry=10.2,target=10.6)
        rows={T:bar(11,10.2),T+5*M:dict(o=10.3,l=9,h=11,c=10.4)}
        def scan(n):
            return b.coarse_exit(c,rows,PRE,T+360*M,T+n*M)
        self.assertEqual(scan(8)['outcome'],'pending')
        self.assertEqual(scan(9)['outcome'],'stop')
        self.assertEqual(scan(9)['net'],-2.2)
        del rows[T]
        self.assertEqual(scan(9)['outcome'],'missing_bar')

    def test_sector_csv(self):
        rows='as of yesterday\nTicker,Name,Sector\nABC,"Test, Inc",Technology\nUSD,Cash,Cash and/or Derivatives'
        self.assertEqual(b.holding_sectors(rows),{'ABC':'Technology'})

    def test_dates(self):
        text='Fund Holdings as of,"Dec 18, 2026"\nTicker,Name,Type,Sector,Asset Class\nA,Name,EQUITY,Industrials,Equity'
        self.assertEqual(b.dated_holdings(text,T.date()),{'A':'Industrials'})
        for d in (10,-3,-4):
            self.assertFalse(b.dated_holdings(text,(T+b.timedelta(days=d)).date()))

    def test_paired(self):
        c=dict(symbol='ABC',signal='qualified',decision=T.isoformat(),qty=1,cost=.02,stop=10,entry=10.2,target=10.6)
        e=('ABC',T,[],{},2,'test',PRE,PRE)
        with patch.object(b.x,'candidate',return_value=c):
            a=b.exit_comparison([e,e],{'ABC':{T:bar(10.3,10.2)}},{'ABC':{}},T+360*M,T+4*M)
        self.assertEqual(a['paired_attempts'],1)
        self.assertEqual(a['minute_outcomes'],{'missing_bar':1})
        self.assertEqual(a['coarse_outcomes'],{'pending':1})
        self.assertEqual(a['matched_minute_counts'],{'unknown':1})

    def test_rejected_entry_is_not_an_exit_attempt(self):
        event=('A',T,[],{},2,'test',PRE,None)
        with patch.object(b.x,'candidate',return_value=None):
            a=b.exit_comparison([event],{},{},T+360*M,T+9*M)
        self.assertEqual(a['signals'],1)
        self.assertEqual(a['paired_attempts'],0)
        self.assertEqual(a['minute_outcomes'],{})
        self.assertEqual(a['coarse_outcomes'],{})

    def test_only_admitted_unknowns(self):
        c=dict(symbol='ABC',signal='qualified',decision=T.isoformat(),qty=1,cost=.02,stop=10,entry=10.2,target=10.6)
        events=[('ABC',T,[],{},2,'test',PRE,None),('ABC',T+5*M,[],{},2,'test',PRE,PRE)]
        with patch.object(b.x,'candidate',side_effect=[c,dict(c,decision=(T+5*M).isoformat())]):
            a=b.x.arm(events,{'ABC':{}},T+360*M,T+9*M,True,False,False)
        self.assertEqual(a['counts'],{'unknown':1,'duplicate':1})
        self.assertEqual(a['unpriced'],{'missing_update':1})
