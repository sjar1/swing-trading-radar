"""Deterministic stress checks independent of historical ranking."""
import random
import unittest
import bot2_bridge as b
from test_bot2_expansion import T,M,PRE


class Paths(unittest.TestCase):
    def test_path_order(self):
        rng=random.Random(21)
        c=dict(decision=T.isoformat(),qty=10,cost=.02,stop=10,entry=10.2,target=10.4)
        for _ in range(2000):
            rows={}
            blocks={}
            p=1020
            for i in range(20):
                end=p+rng.randint(-10,10)
                rows[T+i*M]=dict(o=p/100,l=(min(p,end)-rng.randrange(6))/100,
                                     h=(max(p,end)+rng.randrange(6))/100,c=end/100)
                p=end
            for j in range(0,20,5):
                r=[rows[T+k*M] for k in range(j,j+5)]
                blocks[T+j*M]=dict(o=r[0]['o'],l=min(a['l'] for a in r),h=max(a['h'] for a in r),c=r[-1]['c'])
            minute=b.x.simulate(c,rows,PRE,T+15*M,T+19*M,False)
            five=b.coarse_exit(c,blocks,PRE,T+15*M,T+19*M)
            self.assertLessEqual(five['net'],minute['net'])

    def test_gap(self):
        c=dict(decision=T.isoformat(),qty=10,cost=.02,stop=10,entry=10.2,target=10.4)
        rows={T:dict(o=10.2,l=10.1,h=10.3),T+5*M:dict(o=9.8,h=10.7,l=9.7)}
        a=b.coarse_exit(c,rows,PRE,T+5*M,T+9*M)
        self.assertEqual(a['net'],-4.2)
