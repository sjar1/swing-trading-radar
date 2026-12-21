import unittest
from unittest.mock import patch
import bot2_timing as y
from test_bot2_expansion import T, M, CTX, bar, PRE, frozen, x, SYM

S=SYM[0]
KEY='iex/'+S+'/trend_break/am'


def history(count=10):
    return {f'2026-12-{i:02d}':{KEY:dict(dip=True,failed=False,
            scores={k:(100 if k=='pullback' else -10) for k in y.RULES})}
            for i in range(1,count+1)}


class Timing(unittest.TestCase):
    def test_selection(self):
        d=history()
        self.assertEqual(y.profile(d,KEY,'2026-12-10')['choice'],'skip')
        self.assertEqual(y.profile(d,KEY,'2026-12-21')['choice'],'pullback')
        self.assertEqual(y.profile(d,KEY+'x','2026-12-21')['choice'],'skip')
        d['2026-12-01'][KEY]['scores']['pullback']=None
        self.assertEqual(y.profile(d,KEY,'2026-12-21')['choice'],'skip')

    def test_archive(self):
        d=dict(status='closed',mode='PAPER_DRY_RUN',orders_submitted=0,
               session='2026-12-10',feed='iex',timing=dict(history=history()))
        self.assertEqual(y.previous(d,frozen()),history())
        for k,v in [('feed','sip'),('orders_submitted',1),('status','partial'),
                    ('session','2026-12-21')]:
            with self.assertRaises(ValueError):
                y.previous(dict(d,**{k:v}),frozen())

    def play(self, n, train=True, gap=False, closed=False):
        b=[bar()]*24+[bar(10.2)]
        event=(S,T+25*M,b,CTX,2,'trend_break',PRE,PRE)
        seq=b+[bar(10.12,10.19),bar(10.28,10.12),bar(10.28,10.28),bar(11.5,10.28)]
        seq += [bar(11.5,11.5)]*70
        rows={T+i*M:r for i,r in enumerate(seq)}
        if gap:
            del rows[T+25*M]
        q=dict(ap=10.28,bp=10.27)
        f=frozen()
        if train:
            f['timing_history']=history()
        with patch.object(x.r,'decision_context',return_value=CTX),patch.object(
                x.r,'quote_pair',return_value=(q,q,'ok')) as quotes:
            result=y.report([event,event],{S:rows},{},f,T+(n-1)*M,
                             T+390*M if closed else T+n*M)
            self.assertTrue(all(call.args[1]<T+n*M for call in quotes.call_args_list))
            return result

    def test_sequence(self):
        a=self.play(25)
        self.assertEqual(a['episodes'][0]['state'],'PULLBACK WATCH')
        self.assertEqual(self.play(26)['episodes'][0]['state'],'RECONFIRM')
        b=self.play(29)
        self.assertEqual(len(b['episodes']),1)
        self.assertEqual(b['episodes'][0]['state'],'BUY READY')
        self.assertEqual(b['portfolios']['personalized']['completed'],1)
        self.assertEqual(b['portfolios']['skip']['completed'],0)
        self.assertEqual(b['history'],history())
        self.assertEqual(len(self.play(390,closed=True)['history']),11)

    def test_no_history(self):
        a=self.play(29,False)
        self.assertEqual(a['episodes'][0]['state'],'WAIT')
        self.assertEqual(a['portfolios']['personalized']['completed'],0)
        self.assertEqual(a['portfolios']['immediate']['completed'],1)
        self.assertEqual(self.play(90,False)['episodes'][0]['state'],'AVOID')

    def test_gap(self):
        a=self.play(29,gap=True)
        self.assertEqual(a['portfolios']['personalized']['unknown'],1)
        self.assertIsNone(a['episodes'][0]['training']['dip'])

    def test_compare(self):
        a=dict(status='closed',mode='PAPER_DRY_RUN',orders_submitted=0,
               session='2026-12-21',feed='iex',timing=self.play(390,closed=True))
        out=y.compare([a,a,dict(a,status='partial')])
        self.assertEqual(len(out['sessions']),1)
        self.assertEqual(len(out['results']),14)
        self.assertEqual(out['results']['immediate']['incremental']['stress'],0)
        with self.assertRaises(ValueError):
            y.compare([a,dict(a,feed='sip')])

    def test_technicals(self):
        c=dict(entry=10.4,target=11,market=CTX,rvol=2)
        series=[bar(10+i*.01+(.03 if i%2 else 0),10+i*.01) for i in range(36)]
        q=y.tech.analyze(series,c)
        self.assertFalse(q['reasons'])
        self.assertGreater(q['ema9'],q['ema21'])
        self.assertIn('extension',y.tech.analyze(series+[bar(13,10)],c)['reasons'])
        self.assertIn('trend',y.tech.analyze(series[::-1],c)['reasons'])
        series[5]['h']=10.55
        self.assertAlmostEqual(y.tech.analyze(series,c)['room_to_target'],.25)
        self.assertTrue(y.tech.analyze(series[:10],c)['reasons'])

    def test_rank_never_uses_exit_or_later_candidate(self):
        def item(s,t,score,net):
            return dict(symbol=s,signal='qualified',decision=t,net=net,
                        technicals=dict(score=score,reasons=[]))
        rows=[item('A',1,60,100),item('B',1,70,-100),item('C',2,90,200)]
        self.assertEqual([c['symbol'] for c in y.tech.screen(rows,True)],['B','C'])
        rows[1]['technicals']['reasons']=['trend']
        self.assertEqual(y.tech.screen(rows,True)[0]['symbol'],'A')
