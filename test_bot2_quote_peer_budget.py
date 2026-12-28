import unittest
from copy import deepcopy
import test_bot2_feed_overlap
from bot2_quote_peer_budget import review,compare
from test_bot2_expansion import T,M


def group(n,fresh):return dict(requested=n,counts={'age_le_2s':fresh,'age_5_to_60s':n-fresh},within_2s=fresh,within_5s=fresh,within_60s=n)


def fixture():
    f,r,pub=test_bot2_feed_overlap.FeedOverlap().fixture();names={'universe':group(500,328),'quality_cohort':group(26,25),'benchmarks':group(4,4)}
    common={'universe':group(500,275),'quality_cohort':group(26,25),'benchmarks':group(4,4)}
    start=T+45*M;end=start+M/10
    q=dict(started=start.isoformat(),completed=end.isoformat(),batches=[dict(requested=n,received_at=(start+i*M/60).isoformat()) for i,n in enumerate([100]*5+[4])],
           common_cutoff=dict(status='ok',through=end.isoformat(),groups=common),**names)
    r['latest_iex_quotes']={'status':'ok','data':q};return f,r,pub


class QuotePeerBudget(unittest.TestCase):
    def test_same_messages_insufficient_even_without_batch_age(self):
        f,r,p=fixture();d=review(r,f,p)
        self.assertEqual(d['required_distinct_for_all_peer_targets'],376)
        self.assertEqual(d['own_fresh_shortfall'],48);self.assertEqual(d['common_fresh_shortfall'],101);self.assertEqual(d['common_age_penalty'],53)
        r['latest_iex_quotes']['data']['common_cutoff']={}
        self.assertIsNone(review(r,f,p)['common_fresh_shortfall'])

    def test_common_age_gain_or_bad_batch_not_admitted(self):
        f,r,p=fixture();s=deepcopy(r);s['latest_iex_quotes']['data']['common_cutoff']['groups']['universe']=group(500,329)
        with self.assertRaises(ValueError):review(s,f,p)
        s=deepcopy(r);s['latest_iex_quotes']['data']['batches'][0]['requested']=101
        with self.assertRaises(ValueError):review(s,f,p)

    def test_same_roster_nonsynchronous_pair_bounds(self):
        f,r,p=fixture();s=deepcopy(r);s['captured_at']=(T+47*M).isoformat();q=s['latest_iex_quotes']['data'];q['started']=(T+47*M).isoformat();q['completed']=(T+47*M+M/10).isoformat();q['common_cutoff']['through']=q['completed']
        for i,b in enumerate(q['batches']):b['received_at']=(T+47*M+i*M/60).isoformat()
        q['universe']=group(500,277);q['quality_cohort']=group(26,22);q['common_cutoff']['groups']['universe']=group(500,206);q['common_cutoff']['groups']['quality_cohort']=group(26,22)
        z=compare(r,f,p,s,f,T+48*M)
        self.assertEqual(z['common_fresh_name_bounds'],[21,206]);self.assertFalse(z['exact_15_minute_spacing']);self.assertFalse(z['both_endpoint_coverage_can_reach_full_peer_gate'])
