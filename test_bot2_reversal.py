import unittest
from datetime import timedelta
from test_bot2_expansion import T,M,bar,CTX
import bot2_reversal as v
import bot2_reversal_bars as b


class Reversal(unittest.TestCase):
    def test_compounded(self):
        c=dict(market=dict(relative=.015,returns=dict(IWM=.005)),
               context_test=dict(move=-.01,noise=.0299))
        self.assertEqual(v.phase(c),'no_reversal')
        c['context_test']['noise']=.02
        self.assertEqual(v.phase(c),'partial')
        c['context_test'].update(move=.001,noise=.01)
        self.assertEqual(v.phase(c),'reclaimed')

    def test_absent(self):
        self.assertEqual(v.phase({}),'unavailable')
        with self.assertRaises(ValueError):
            v.select({'2026-10-01':{}})

    def setUp(self):
        self.at=T+30*M
        self.history={(T-timedelta(days=i)).date():{(self.at-M).time():.01} for i in range(1,15)}
        self.market=dict(CTX,as_of=(self.at-M).isoformat())
        self.rows={T+i*M:bar(10.15,10.18) for i in range(31)}
        self.rows[T]=bar(10.4,10.5)
        for i in range(25,30):
            self.rows[T+i*M]=bar(10.24,10.18)
        self.rows[T+29*M]=bar(10.35,10.2)

    def detect(self):
        return b.detect(T,self.at,self.rows,self.history,self.market,1.25)

    def test_no_lookahead(self):
        self.assertEqual(self.detect(),'confirmed')
        self.rows[self.at]=bar(99,99)
        self.assertEqual(self.detect(),'confirmed')
        self.market['as_of']=self.at.isoformat()
        self.assertEqual(self.detect(),'context')

    def test_missing_bar(self):
        del self.rows[T+10*M]
        self.assertEqual(self.detect(),'missing_bar')

    def test_history(self):
        self.history[T.date()]=self.history.pop(next(iter(self.history)))
        self.assertEqual(self.detect(),'history')

    def test_not_first_breach(self):
        self.rows[T+29*M]=bar(10.25,10.22)
        self.assertEqual(self.detect(),'unconfirmed')

    def test_quote_required(self):
        volumes={'X':{d:[10000]*78 for d in self.history}}
        result=b.replay(T,self.at,T+360*M,{'X':self.rows},{'X':self.history},volumes,
                        {('X',self.at):self.market},{})
        self.assertEqual(result['stages']['no_valid_prior'],1)
        self.assertEqual(result['book']['completed'],0)

    def simulate(self,post=True):
        self.rows[self.at]=bar(10.4,10.35)
        self.rows[self.at+M]=bar(11.2,10.4)
        quotes=[{'t':(self.at+timedelta(seconds=i)).isoformat(),'ap':10.35,
                 'bp':10.34,'bs':100,'as':100} for i in ([-1,1] if post else [-1])]
        volumes={'X':{d:[10000]*78 for d in self.history}}
        return b.replay(T,self.at+M,T+360*M,{'X':self.rows},{'X':self.history},volumes,
                        {('X',self.at):self.market},{('X',self.at):quotes})['book']

    def test_exit_and_risk(self):
        result=self.simulate()
        self.assertEqual(result['completed'],1)
        trade=result['closed'][0]
        self.assertEqual(trade['outcome'],'target')
        self.assertLessEqual(trade['qty']*trade['entry'],400)
        self.assertLessEqual(trade['qty']*(trade['entry']-trade['stop']+trade['cost']+.02),25)
        self.assertEqual(result['net_cents']-result['stress_cents'],2*trade['qty'])

    def test_no_imputed_fill(self):
        result=self.simulate(False)
        self.assertEqual(result['completed'],0)
        self.assertEqual(result['unpriced'],{'missing_update':1})
