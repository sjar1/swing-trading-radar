import unittest
from unittest.mock import patch
import bot2_expansion as x

M = x.M
T = x.datetime(2026,12,21,9,30,tzinfo=x.e.NY)
DAY = dict(date='2026-12-21',open='09:30',close='16:00')
W = x.session_window(DAY,T)
SYM = ['X'+chr(65+i//26)+chr(65+i%26) for i in range(500)]
PRE = dict(bp=10.19,ap=10.20)
CTX = dict(advancing=4,returns=dict(IWM=.001),breadth=.7,relative=.01,volatility=.001)


def bar(c=10.1,o=10.1,v=4000):
    return dict(o=o,c=c,l=min(o,c)-.05,h=max(o,c)+.05,v=v)


def frozen():
    return dict(window=dict(W),feed='iex',frozen_at=(T-M).isoformat(),
                prior=[(T-1440*i*M).isoformat() for i in range(1,15)],
                volumes={s:[[10000]*78]*14 for s in SYM})


class Expansion(unittest.TestCase):
    def test_frozen_fixture_window_is_not_shared(self):
        a=frozen();a['window']['close']=(T+210*M).isoformat()
        self.assertEqual(frozen()['window']['close'],(T+390*M).isoformat())

    def test_universe(self):
        q = [dict(symbol=s,marketCap=300e6,averageDailyVolume3Month=1000,
                  currency='USD',quoteType='EQUITY') for s in SYM]
        a = [{'symbol':s,'status':'active','tradable':True,'exchange':'NYSE',
              'class':'us_equity'} for s in SYM]
        self.assertEqual(x.universe(q+q,a),SYM)
        q[1]['marketCap']=10e9
        a[2]['tradable']=False
        q[3]['quoteType']='ETF'
        self.assertEqual(len(x.universe(q,a)),497)

    def test_prior_only_volume(self):
        d = {T+i*M:bar() for i in range(10)}
        p = [[20000,10000] for _ in range(14)]
        self.assertEqual(x.ratio(d,T,10,p),2)
        self.assertEqual(x.ratio(d,T,5,p),1)
        p[3][1]=None
        self.assertIsNone(x.ratio(d,T,10,p))
        del d[T]
        self.assertIsNone(x.ratio(d,T,5,p))

    def test_market(self):
        trend = [bar()]*24+[bar(10.2)]
        self.assertEqual(x.setup(trend,CTX,2),'trend_break')
        self.assertEqual(x.setup(trend,dict(CTX,advancing=3),2),'mixed_reclaim')
        self.assertIsNone(x.setup(trend,dict(CTX,advancing=2),2))
        self.assertIsNone(x.setup(trend,CTX,1.24))

    def test_execution(self):
        a = ('ABC',T,[bar()]*24+[bar(10.2)],CTX,2,'trend_break')
        self.assertIsNone(x.candidate(*a,dict(bp=10.18,ap=10.20),True))
        c = x.candidate(*a,PRE,True)
        self.assertLessEqual(c['qty']*c['entry'],400)
        self.assertLessEqual(c['qty']*(c['entry']-c['stop']+c['cost']+.02),25)
        self.assertEqual(x.simulate(c,{},None,T+360*M,T,True)['outcome'],'missing_update')
        self.assertEqual(x.simulate(c,{},PRE,T+360*M,T,True)['outcome'],'missing_bar')

    def test_trailing_gap(self):
        c = dict(decision=T.isoformat(),entry=10,stop=9,target=13,cost=.02,qty=1)
        rows = {T:bar(11.5,10),T+M:bar(10.3,10.2)}
        post = dict(ap=10)
        a = (c,rows,post,T+360*M,T+M)
        self.assertEqual(x.simulate(*a,True)['exit_price'],10.2)
        self.assertEqual(x.simulate(*a,False)['outcome'],'pending')
        rows[T]=dict(o=10,l=8,h=14,c=11)
        self.assertEqual(x.simulate(*a,True)['exit_price'],9)

    def test_retry(self):
        events = []
        rows = {}
        for i,price in [(0,10.2),(5,11.2),(20,11.2),(40,12.2)]:
            q = dict(ap=price,bp=price-.01)
            events.append(('ABC',T+i*M,[bar(price,price-.1)]*25,CTX,2,'trend_break',q,q))
            rows[T+i*M]=bar(price,price)
            rows[T+(i+1)*M]=bar(price+.7,price)
        a = (events,{'ABC':rows},T+360*M,T+45*M,False,False)
        self.assertEqual(x.arm(*a,False)['completed'],1)
        out = x.arm(*a,True)
        self.assertEqual(out['completed'],2)
        self.assertEqual(out['closed'][1]['decision'],(T+20*M).isoformat())

    def test_stale(self):
        with self.assertRaises(ValueError):
            x.scan(frozen(),T+1440*M)
        bad = frozen()
        bad['prior'][0]=T.isoformat()
        with self.assertRaises(ValueError):
            x.scan(bad,T+30*M)

    def test_full_scan(self):
        def fake(start,end,feed,symbols):
            data = {}
            for s in symbols:
                rows = {T+i*M:bar(10.1+i*.0002,10.1+i*.0002) for i in range(32)}
                if s==SYM[0]:
                    rows[T+24*M]=bar(10.2)
                    rows[T+25*M]=bar(10.2,10.2)
                    rows[T+26*M]=bar(10.9,10.2)
                data[s]=rows
            return data
        with patch.object(x,'minutes',fake),patch.object(x.r,'quote_pair',return_value=(PRE,PRE,'ok')):
            out = x.scan(frozen(),T+32*M)
        self.assertEqual(out['screened'],500)
        self.assertEqual(len(out['watch']),50)
        self.assertEqual(out['variants']['combined']['completed'],1)
        self.assertEqual(out['orders_submitted'],0)

    def test_simultaneous_capacity(self):
        events, data = [], {}
        for s in SYM[:8]:
            events.append((s,T,[bar(10.2)]*25,CTX,2,'trend_break',PRE,PRE))
            data[s]={T:bar(10.2,10.2),T+M:bar(11,10.2)}
        out=x.arm(events,data,T+360*M,T+2*M,True,True,True)
        self.assertEqual(out['slots'],5)
        self.assertLessEqual(out['peak'],200000)
        self.assertEqual(out['counts']['capacity'],3)
        self.assertEqual(out['completed'],5)

    def test_short_day(self):
        c=dict(decision=T.isoformat(),entry=10,stop=9,target=13,cost=.02,qty=1)
        w=x.session_window(dict(DAY,close='13:00'),T)
        flat=x.parse(w['flatten_start'])
        rows={T+i*M:bar(10,10) for i in range(181)}
        result=x.simulate(c,rows,dict(ap=10),flat,flat,True)
        self.assertEqual(result['outcome'],'session_flatten')
        self.assertEqual(result['exit_minute'],flat.isoformat())

    def test_missing_index(self):
        with patch.object(x,'minutes',side_effect=lambda a,b,c,ss:{s:{} for s in ss}):
            with self.assertRaisesRegex(ValueError,'coverage'):
                x.scan(frozen(),T+30*M)

    def test_late_freeze(self):
        with patch.object(x.e,'api',return_value=[DAY]):
            with self.assertRaisesRegex(ValueError,'before open'):
                x.prepare(T,None,'iex')

    def test_no_data_lookahead(self):
        data={s:{T+i*M:bar() for i in range(5)} for s in SYM}
        p=frozen()['volumes']
        before=x.watchlist(data,T,p)
        data[SYM[-1]][T+5*M]=bar(v=10000000)
        self.assertEqual(x.watchlist(data,T,p),before)

    def test_cost_grid(self):
        self.assertEqual(x.sensitivity(400,100),{'0':400,'1':300,'2':200,'3':100,'5':-100})
        self.assertIsNone(x.summary([])['break_even_extra_cents'])

    def test_matrix(self):
        events = [('ABC',T,[bar(10.2)]*25,CTX,2,'trend_break',PRE,PRE)]
        data = {'ABC':{T:bar(10.2,10.2),T+M:bar(11,10.2)}}
        out = x.combinations(events,data,T+360*M,T+2*M)
        self.assertEqual(len(out),24)
        self.assertEqual(out['mixed_reclaim_reference']['completed'],0)
        self.assertEqual(out['trend_break_reference']['completed'],1)
        for row in out.values():
            self.assertEqual(row['stress_cents'],row['cost_grid_cents']['2'])
            self.assertEqual(row['net_cents'],row['cost_grid_cents']['0'])

    def test_collection(self):
        import bot2_collection as runner
        r = dict(mode='PAPER_DRY_RUN',orders_submitted=0,status='closed',feed='iex',
                 session='2026-12-21',variants=x.combinations([],{},T,T))
        a = runner.compare([r,r,dict(r,status='partial')])
        self.assertEqual(len(a['sessions']),1)
        self.assertEqual(len(a['variants']),24)
        for other in [dict(r,feed='sip'),dict(r,orders_submitted=1),dict(r,variants={}),
                      dict(r,screened=400)]:
            with self.assertRaises(ValueError):
                runner.compare([r,other])

    def test_lag_uses_earlier_peers(self):
        ranked=SYM[:21]
        d={s:{T:bar(),T+5*M:bar(10.2),T+6*M:bar(9)} for s in ranked}
        d[SYM[0]][T+5*M]=bar()
        self.assertTrue(x.impulse(SYM[0],T+11*M,d,ranked))
        for s in ranked[1:6]:
            del d[s][T]
        self.assertIsNone(x.impulse(SYM[0],T+11*M,d,ranked))

    def test_flat_leaders(self):
        d={s:{T+i*M:bar() for i in range(6)} for s in SYM[:22]}
        d[SYM[21]][T+5*M]=bar(v=999999)
        ranked=x.leaders(d,T)
        self.assertNotIn(SYM[21],ranked)
        self.assertFalse(x.impulse(SYM[0],T+11*M,d,ranked))

    def test_pagination(self):
        a=dict(bars={'ABC':[dict(t=T.isoformat())]},next_page_token='next')
        b=dict(bars={'ABC':[dict(t=(T+M).isoformat())]})
        with patch.object(x.r,'historical_get',side_effect=[a,b]) as get:
            self.assertEqual(len(x.minutes(T,T+M,'iex',['ABC'])['ABC']),2)
            self.assertIn('page_token=next',get.call_args.args[0])
        with patch.object(x.r,'historical_get',side_effect=[a,a]):
            with self.assertRaisesRegex(ValueError,'pagination'):
                x.minutes(T,T+M,'iex',['ABC'])

    def test_discovery_fallback(self):
        with patch.object(x.e,'api',return_value=[]),patch.object(x,'yahoo',side_effect=OSError),patch.object(x,'nasdaq',return_value=[]),patch.object(x,'universe',return_value=SYM):
            self.assertEqual(x.discover()[0],SYM)

    def test_pressure(self):
        self.assertEqual(x.pressure([dict(h=10,l=10,c=10,v=5)]),0)
        self.assertAlmostEqual(x.pressure([dict(h=11,l=10,c=11,v=3),
                                           dict(h=11,l=10,c=10,v=1)]),.5)

    def test_persistence(self):
        bars = [bar()]*20+[bar(10.2)]*5
        rows = {T+i*M:b for i,b in enumerate(bars)}
        rows[T+25*M]=bar(10.2,10.2)
        rows[T+26*M]=bar(11,10.2)
        event=('ABC',T+25*M,bars,CTX,2,'trend_break',PRE,PRE)
        history=[[10000]*78 for _ in range(14)]
        def run():
            return x.persistence_trial([event],{'ABC':rows},{'ABC':history},T,T+360*M,T+26*M)
        self.assertEqual(run()['both']['completed'],1)
        for d in history:
            d[3]=25000
        self.assertEqual(run()['fresh']['completed'],1)
        self.assertEqual(run()['both']['completed'],0)
        history[0][3]=None
        self.assertEqual(run()['missing'],1)

    def test_lower_volume_probe(self):
        def fake(start,end,feed,symbols):
            data = {s:{T+i*M:bar(10.1+i*.0002,10.1+i*.0002) for i in range(32)}
                    for s in symbols}
            data[SYM[0]].update({T+24*M:bar(10.2),T+25*M:bar(10.2,10.2),T+26*M:bar(10.9,10.2)})
            del data[SYM[1]][T+21*M]
            return data
        snap=frozen()
        for d in snap['volumes'][SYM[0]]:
            d[4]=20000
        with patch.object(x,'minutes',fake),patch.object(x.r,'quote_pair',return_value=(PRE,PRE,'ok')):
            a=x.scan(snap,T+32*M)
        levels=a['volume_probe']['levels']
        self.assertEqual(a['events'],0)
        self.assertEqual(levels['125']['completed'],0)
        self.assertEqual(levels['100']['completed'],1)
        self.assertEqual(levels['0']['stages']['missing_current_volume'],1)
        for level in levels.values():
            self.assertEqual(sum(level['stages'].values()),100)
