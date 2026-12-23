import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from datetime import timedelta
from test_bot2_confidence_experiment import sample
from test_bot2_expansion import T,M,SYM
import bot2_strategy_quotes as s


def response(t,after=True):
    pre=dict(t=(t-timedelta(seconds=1)).isoformat(),bp=10,ap=10.01,bs=1,**{'as':1})
    post=dict(pre,t=(t+timedelta(seconds=1)).isoformat())
    return {'quotes':[pre,post] if after else [pre]}


class Quotes(unittest.TestCase):
    def test_actual_core_plans_before_quote_outcome(self):
        f,m,n,q,feed,cutoff=sample()
        with patch.object(s.x.r,'historical_get',side_effect=AssertionError('network')):
            keys,meta=s.plan(f,m,cutoff)
        self.assertEqual(keys,[(SYM[0],T+25*M)])
        self.assertEqual(meta['planned_quote_keys'],1)
        self.assertEqual(meta['thresholds']['0']['prequote_keys'],1)
        self.assertEqual(meta['thresholds']['125']['prequote_keys'],1)
        self.assertEqual(sum(meta['thresholds']['125']['first_failure'].values()),meta['volume_checks'])
    def test_bounded_reuse_and_unknown(self):
        t=T+25*M
        keys=[(a,t) for a in SYM[:3]]
        records={SYM[0]+'/'+t.isoformat():[None,None,'no_valid_prior']}
        with patch.object(s,'quote_once',return_value=(None,None,'no_valid_prior')) as fn:
            out=s.collect(keys,'iex',records,None,clock=lambda:0,pause=lambda _:None,max_requests=1)
        self.assertEqual(out['requested'],1);self.assertEqual(out['reused'],1)
        self.assertEqual(out['observed'],2);self.assertEqual(out['uncaptured'],1)
        self.assertEqual(out['stop'],'request_cap');self.assertEqual(fn.call_count,1)
    def test_empty_plan_not_coverage_success(self):
        out=s.collect([],'iex',{},None,clock=lambda:0,pause=lambda _:None)
        self.assertIsNone(out['complete'])
        self.assertEqual(out['requested'],0)

    def test_cap_and_deadline(self):
        t=T+25*M;keys=[(SYM[0],t)]
        out=s.collect(keys,'iex',{},None,clock=lambda:0,pause=lambda _:None,seconds=15)
        self.assertEqual(out['requested'],0);self.assertEqual(out['stop'],'time_cap')
        with self.assertRaises(ValueError):s.collect(keys,'iex',{},None,max_requests=31)
    def test_single_get_and_no_retry(self):
        t=T+25*M
        def get(base,path):
            self.assertEqual(base,s.x.e.DATA)
            self.assertIn('/v2/stocks/'+SYM[0]+'/quotes?',path)
            self.assertIn('feed=sip',path)
            return response(t)
        got=s.collect([(SYM[0],t)],'sip',{},get,clock=lambda:0,pause=lambda _:None)
        self.assertEqual(got['observed_statuses'],{'ok':1})
        with patch.object(s,'quote_once',side_effect=HTTPError('url',429,'limit',None,None)) as fn:
            out=s.collect([(a,t) for a in SYM[:3]],'iex',{},None,clock=lambda:0,pause=lambda _:None)
        self.assertEqual(fn.call_count,1);self.assertEqual(out['uncaptured'],3)
        self.assertEqual(out['stop'],'provider_http_error')
    def test_truncated_not_observed(self):
        t=T+25*M
        out=s.collect([(a,t) for a in SYM[:2]],'iex',{},lambda *args:{'next_page_token':'x'},
                      clock=lambda:0,pause=lambda _:None)
        self.assertEqual(out['observed'],0);self.assertEqual(out['requested'],1)
    def test_pairing_unknown_not_agreement(self):
        t=T+25*M;keys=[(a,t) for a in SYM[:2]]
        a={SYM[0]+'/'+t.isoformat():[None,None,'ok'],SYM[1]+'/'+t.isoformat():[None,None,'truncated']}
        b={SYM[0]+'/'+t.isoformat():[None,None,'ok']}
        self.assertEqual(s.paired(keys,a,b),dict(planned=2,observed_both=1,both_valid_pair=1,uncaptured_either=1))
    def test_bad_quote_window_rejected(self):
        t=T+25*M
        with self.assertRaises(ValueError):s.quote_once(lambda *args:response(t+M),SYM[0],t,'iex')
    def test_no_valid_update_observed(self):
        t=T+25*M
        q=s.quote_once(lambda *args:response(t,False),SYM[0],t,'iex')
        self.assertEqual(q[2],'no_valid_update');self.assertIsNotNone(q[0]);self.assertIsNone(q[1])

from datetime import datetime,timedelta,timezone
from itertools import product,combinations
import bot2_strategy_quotes as q

BUDGET_T=datetime(2026,12,23,15,0,tzinfo=timezone.utc)


def keys(n):
    return [(chr(65+i),BUDGET_T+timedelta(minutes=5*i)) for i in range(n)]


def records(ks,status='ok',marker=None):
    return {s+'/'+t.isoformat():[marker,None,status] for s,t in ks}


class QuoteBudget(unittest.TestCase):
    def test_asymmetric_reuse_improves_matched_headroom(self):
        ks=keys(4);a=records([ks[0]]);b=records([ks[3]])
        r=q.plan_requests(ks,a,b,iex_budget=1,sip_budget=1)
        self.assertEqual(r['iex'],[ks[3]])
        self.assertEqual(r['sip'],[ks[0]])
        self.assertEqual(r['meta']['old_potential_matched'],1)
        self.assertEqual(r['meta']['potential_matched'],2)
        self.assertEqual(r['meta']['potential_unobserved_either'],2)
        self.assertFalse(r['meta']['potential_both_complete'])

    def test_zero_plan_unknown_not_success(self):
        r=q.plan_requests([],{},{});self.assertIsNone(r['meta']['potential_both_complete'])
        self.assertEqual(r['meta']['requested_target_iex']['keys'],0)

    def test_observed_bad_quote_not_retried_and_ignores_prices(self):
        ks=keys(4);a=records(ks[:1],'no_valid_prior');b=records(ks[3:],'no_valid_update')
        p=q.plan_requests(ks,a,b,iex_budget=1,sip_budget=1)
        a=records(ks[:1],'ok',marker={'ap':1000});b=records(ks[3:],'ok',marker={'bp':1})
        self.assertEqual(p,q.plan_requests(ks,a,b,iex_budget=1,sip_budget=1))

    def test_sip_unused_when_iex_bottleneck(self):
        ks=keys(4);r=q.plan_requests(ks,{}, {},iex_budget=1,sip_budget=3)
        self.assertEqual(len(r['iex']),1)
        self.assertEqual(r['sip'],r['iex'])
        self.assertEqual(r['meta']['potential_matched'],1)

    def test_preserve_iex_only_core_coverage(self):
        ks=keys(4);r=q.plan_requests(ks,{}, {},iex_budget=4,sip_budget=1)
        self.assertEqual(len(r['iex']),4)
        self.assertEqual(len(r['sip']),1)
        self.assertTrue(r['meta']['potential_iex_complete'])
        self.assertFalse(r['meta']['potential_both_complete'])

    def test_unobserved_truncated_and_bad_keys(self):
        ks=keys(2);r=q.plan_requests(ks,records(ks,'truncated'),{},iex_budget=2,sip_budget=2)
        self.assertEqual(r['meta']['observed_neither'],2)
        with self.assertRaises(ValueError):q.plan_requests(ks+ks,{}, {})
        with self.assertRaises(ValueError):q.plan_requests(ks,{}, {},sip_budget=31)

    def test_optimal_exhaustive_small_populations(self):
        ks=keys(3)
        # All four prior observed-state possibilities per key, caps 0..3.
        for states in product(range(4),repeat=len(ks)):
            a={k for k,s in zip(ks,states) if s&1};b={k for k,s in zip(ks,states) if s&2}
            for ca,cb in product(range(4),repeat=2):
                r=q.plan_requests(ks,records(a),records(b),iex_budget=ca,sip_budget=cb)
                options=lambda known,cap:[set(s) for j in range(cap+1) for s in combinations(set(ks)-known,j)]
                best=max(len((a|sa)&(b|sb)) for sa in options(a,ca) for sb in options(b,cb))
                self.assertEqual(r['meta']['potential_matched'],best)
                self.assertEqual(len(r['iex']),min(ca,len(set(ks)-a)))

    def test_time_spread_with_equal_known_status(self):
        ks=keys(24);r=q.plan_requests(ks,{}, {},iex_budget=4,sip_budget=4)
        bins={t.hour*2+t.minute//30 for _,t in r['iex']}
        self.assertEqual(len(bins),4)
        self.assertEqual(r['iex'],r['sip'])

