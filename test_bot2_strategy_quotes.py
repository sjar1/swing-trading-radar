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
