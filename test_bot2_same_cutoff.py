import copy
from itertools import product
import unittest
from bot2_same_cutoff import common_support,compare
from bot2_data_confidence import snapshot_id
import test_bot2_feed_overlap
from test_bot2_expansion import T,M


class SameCutoff(unittest.TestCase):
    def test_sharp_bounds_exhaustive(self):
        for old_size,new_size in product(range(4),repeat=2):
            for shared in range(min(old_size,new_size)+1):
                old=list(range(old_size));new=list(range(shared))+list(range(old_size,old_size+new_size-shared))
                for a,b in product(range(old_size+1),range(new_size+1)):
                    o=[sum(x[:shared]) for x in product((0,1),repeat=old_size) if sum(x)==a]
                    n=[sum(x[:shared]) for x in product((0,1),repeat=new_size) if sum(x)==b]
                    r=common_support(a,b,old,new,1)
                    self.assertEqual(r['previous_shared'],[min(o),max(o)])
                    self.assertEqual(r['current_shared'],[min(n),max(n)])
                    self.assertEqual(r['shared_delta'],[min(n)-max(o),max(n)-min(o)] if shared else None)

    def test_roster_churn_does_not_identify_cohort_improvement(self):
        r=common_support(1234,1304,range(26),range(18,44),55)
        self.assertEqual(r['shared_delta'],[-126,196]);self.assertEqual(r['direction'],'not_identified')
        r=common_support(16487,15347,range(500),range(4,504),55)
        self.assertEqual(r['shared_delta'],[-1360,-920]);self.assertEqual(r['direction'],'decrease')
        for args in ((-1,1,['A'],['A'],1),(1,1,['A'],['A'],0),(2,1,['A'],['A'],1)):
            with self.assertRaises(ValueError):common_support(*args)

    def test_validated_distinct_equal_window_and_missing(self):
        f,r,p=test_bot2_feed_overlap.FeedOverlap().fixture();g=copy.deepcopy(f);s=copy.deepcopy(r)
        # Move the validated receipt and window one session forward.
        g['window']['date']='2026-12-22'
        for key in ('open','close','entry_end'):
            from bot2_data_confidence import timestamp
            g['window'][key]=(timestamp(g['window'][key])+1440*M).isoformat()
        g['frozen_at']=(T+1439*M).isoformat();s.update(session=g['window']['date'],snapshot_id=snapshot_id(g),
                  through=(T+1464*M).isoformat(),captured_at=(T+1485*M).isoformat())
        result=compare(r,f,p,s,g,p+1440*M)
        self.assertEqual(result['status'],'bounded');self.assertEqual(result['metrics']['minute']['universe']['iex']['shared_delta'],[0,0])
        with self.assertRaises(ValueError):compare(r,f,p,r,f,p)
        s['feeds']['sip']={'status':'unavailable'}
        self.assertEqual(compare(r,f,p,s,g,p+1440*M)['status'],'unavailable')
        # A later valid 30-minute cutoff is not a comparison of the same window.
        s.update(through=(T+1469*M).isoformat(),captured_at=(T+1490*M).isoformat())
        s['feeds']=copy.deepcopy(r['feeds'])
        for feed in s['feeds'].values():
            q=feed['quality']
            for z in (q,q['quality_cohort']):
                n=z['expected_minutes']//25
                z['expected_minutes']+=5*n;z['expected_five_minute_blocks']+=n
                z['blocks']['missing_both']+=n
        self.assertEqual(compare(r,f,p,s,g,p+1445*M)['reason'],'Different elapsed matched windows')
