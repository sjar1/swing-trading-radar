import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import T,M,bar,frozen
import bot2_data_confidence as c

def fixture():
    f=frozen();f['prior'].sort()
    f['volumes']={s:[[10000]*78 for _ in range(14)] for s in ['AAA','BBB','CCC','DDD','EEE','FFF','GGG','HHH']}
    decision=T+30*M
    names=list(f['volumes'])+list(c.PROXIES)
    minute={s:{T+i*M:bar() for i in range(30)} for s in names}
    native={s:{T+25*M:bar(v=20000)} for s in names}
    quotes={s:dict(t=(decision-timedelta(seconds=1)).isoformat(),bp=10,ap=10.01,bs=1,**{'as':1}) for s in f['volumes']}
    return f,minute,native,quotes,decision

class Confidence(unittest.TestCase):
    def run_screen(self,f,minute,native,quotes,decision,feed='iex'):
        return c.at_decision(f,minute,native,quotes,decision,feed,decision-M)
    def test_complete(self):
        r=self.run_screen(*fixture())
        self.assertTrue(all(x['screen_complete'] and x['index']==100 for x in r['rows'].values()))
    def test_native_not_price_recovery(self):
        f,m,n,q,d=fixture();m['AAA'].pop(d-M)
        x=self.run_screen(f,m,n,q,d)['rows']['AAA']
        self.assertTrue(x['native_available']);self.assertFalse(x['screen_complete'])
        self.assertIn('minute_gap',x['reasons'])
    def test_dia_missing_blocks_all(self):
        f,m,n,q,d=fixture();m['DIA'].pop(d-M)
        r=self.run_screen(f,m,n,q,d)
        self.assertEqual(r['benchmark_missing']['DIA'],1)
        self.assertTrue(all('benchmark_gap' in x['reasons'] for x in r['rows'].values()))
    def test_stale_or_future_quote(self):
        f,m,n,q,d=fixture();q['AAA']['t']=(d-timedelta(seconds=6)).isoformat()
        q['BBB']['t']=(d+timedelta(seconds=1)).isoformat()
        r=self.run_screen(f,m,n,q,d)['rows']
        self.assertEqual(r['AAA']['index'],0)
        self.assertEqual(r['BBB']['quote_status'],'not_prior')
        self.assertFalse(r['BBB']['screen_complete'])
    def test_missing_quotes_unknown_not_zero(self):
        f,m,n,q,d=fixture();q.pop('AAA')
        r=self.run_screen(f,m,n,q,d)['rows']['AAA']
        self.assertIsNone(r['index']);self.assertFalse(r['screen_complete'])
        self.assertEqual(r['quote_status'],'not_sampled')
    def test_sip_prior_not_relabelled(self):
        r=self.run_screen(*fixture(),feed='sip')
        self.assertTrue(all(x['prior_blocks'] is None and x['index'] is None for x in r['rows'].values()))
    def test_future_bars_not_consumed(self):
        f,m,n,q,d=fixture()
        before=self.run_screen(f,m,n,q,d)
        for s in m:m[s][d+M]=bar(c=100)
        for s in n:n[s][d]=bar(v=100000)
        self.assertEqual(before,self.run_screen(f,m,n,q,d))
    def test_missing_prior_or_native(self):
        f,m,n,q,d=fixture();f['volumes']['AAA'][0][5]=None;n['BBB'].clear()
        r=self.run_screen(f,m,n,q,d)['rows']
        self.assertIn('prior_volume_incomplete',r['AAA']['reasons'])
        self.assertEqual(r['BBB']['index'],0)
    def test_peer_gaps(self):
        f,m,n,q,d=fixture()
        for s in ('CCC','DDD','EEE'):m[s].pop(d-M)
        r=self.run_screen(f,m,n,q,d)['rows']['AAA']
        self.assertIn('peer_coverage',r['reasons'])
    def test_incomplete_cutoff_rejected(self):
        f,m,n,q,d=fixture()
        with self.assertRaises(ValueError):c.at_decision(f,m,n,q,d,'iex',d-2*M)
    def test_worst_day_not_total_only(self):
        f,*_=fixture();bins=c.cohort.indices(f)
        for j in bins[:8]:f['volumes']['AAA'][0][j]=None
        for day in f['volumes']['BBB'][:3]:
            for j in bins[:3]:day[j]=None
        self.assertLess(c.prior_rank(f,8).index('BBB'),c.prior_rank(f,8).index('AAA'))
    def test_intersection_bounds(self):
        self.assertEqual(c.intersection_bounds(10,[7,8]),(5,7))
        self.assertEqual(c.intersection_bounds(10,[3,4]),(0,3))
        with self.assertRaises(ValueError):c.intersection_bounds(10,[11])

    def test_shadow_does_not_use_post(self):
        f,m,n,q,d=fixture()
        records={'AAA/'+d.isoformat():[None,q['AAA'],'no_valid_prior'],
                 'BBB/'+d.isoformat():[q['BBB'],None,'no_valid_update']}
        result=c.shadow_summary(f,m,n,records,[d],'iex',d-M,['AAA','BBB'])
        g=result['decisions'][0]['groups']['quality_cohort']
        self.assertEqual(g['complete'],1)
        self.assertEqual(g['index_buckets'],{'unobserved':1,'100':1})
        self.assertEqual(g['reasons']['quote_unavailable'],1)
        self.assertNotIn('AAA',str(result))
    def test_quote_boundary_5_seconds(self):
        f,m,n,q,d=fixture()
        q['AAA']['t']=(d-timedelta(seconds=5)).isoformat()
        self.assertTrue(self.run_screen(f,m,n,q,d)['rows']['AAA']['screen_complete'])
        q['AAA']['t']=d.isoformat()
        self.assertFalse(self.run_screen(f,m,n,q,d)['rows']['AAA']['screen_complete'])
    def test_quote_crossed_and_invalid_size(self):
        f,m,n,q,d=fixture();q['AAA']['bp']=11;q['BBB']['as']=0
        r=self.run_screen(f,m,n,q,d)['rows']
        self.assertEqual(r['AAA']['quote_status'],'invalid')
        self.assertEqual(r['BBB']['quote_status'],'invalid')
    def test_market_unknown_not_promoted_in_aggregate(self):
        f,m,n,q,d=fixture()
        g=dict(expected_minutes=26*25,recent=dict(full22=20,peer_pairs=20,proxy_complete=False,proxy_missing={'DIA':1}))
        a=dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',status='partial',session=T.date().isoformat(),
          through=(d-M).isoformat(),quality_cohort={'symbols':[str(x) for x in range(26)]},
          feeds={'iex':{'status':'ok','quality':dict(g,quality_cohort=g)}})
        self.assertEqual(c.aggregate(a)['feeds']['iex']['groups']['universe']['all_inputs_complete_upper_bound'],0)
        self.assertEqual(c.aggregate(a)['feeds']['sip']['status'],'unavailable')

    def test_benchmark_sign_disagreement_and_unknown(self):
        f,m,n,q,d=fixture()
        for symbol in c.PROXIES:
            m[symbol][d-M]=dict(o=10,h=12,l=9,c=11,v=100)
            m[symbol][d-16*M]=dict(o=10,h=12,l=9,c=10,v=100)
        self.assertTrue(c.benchmark_context(m,d)['agreement'])
        m['DIA'][d-M]['c']=9
        self.assertFalse(c.benchmark_context(m,d)['agreement'])
        m['DIA'].pop(d-M)
        r=c.benchmark_context(m,d)
        self.assertTrue(r['three_all_advancing'])
        self.assertIsNone(r['four_all_advancing'])
        self.assertIsNone(r['agreement'])

    def test_wrong_session_cutoff_rejected(self):
        f,m,n,q,d=fixture()
        with self.assertRaises(ValueError):
            c.at_decision(f,m,n,q,d,'iex',d+timedelta(days=1))

class EntryWindowAudit(unittest.TestCase):
    def sample(self,minutes=35):
        f,*_=fixture()
        names=set(f['volumes'])|set(c.PROXIES)
        m={s:{T+i*M:bar(c=10+i*.01) for i in range(minutes)} for s in names}
        n={s:{T+i*M:bar(c=10+(i+4)*.01) for i in range(0,minutes-4,5)} for s in names}
        return f,m,n,T+(minutes-1)*M

    def audit(self,f,m,n,t,feed='iex'):
        return c.entry_window_audit(f,m,n,feed,t)

    def test_full_joint_prequote_denominators(self):
        f,m,n,t=self.sample()
        r=self.audit(f,m,n,t)
        self.assertEqual(r['entry_decisions'],3)
        self.assertEqual(r['status'],'partial')
        g=r['groups']['universe']
        self.assertEqual(g['slots'],24)
        self.assertEqual(g['strict_prequote_complete'],24)
        self.assertEqual(g['price_native_market_peer_complete'],24)
        self.assertEqual(g['multiple_missing_inputs'],0)
        self.assertEqual(r['benchmark_windows']['strict_four_complete'],3)
        self.assertEqual(r['proxies']['DIA']['matched_exact_closes'],3)
        self.assertEqual(r['benchmark_windows']['matched_advancing_count_agree'],3)
        self.assertNotIn('AAA',str(r))
        self.assertNotIn('quote_not_sampled',str(r))
        self.assertNotIn('10.01',str(r))

    def test_dia_native_headroom_not_recovery(self):
        f,m,n,t=self.sample(25)
        m['DIA'].pop(t)
        r=self.audit(f,m,n,t)
        self.assertEqual(r['benchmark_windows']['strict_four_complete'],0)
        self.assertEqual(r['benchmark_windows']['only_dia_missing'],1)
        self.assertEqual(r['benchmark_windows']['only_dia_missing_native_pair_available'],1)
        self.assertEqual(r['proxies']['DIA']['native_pair_minute_pair_missing'],1)
        self.assertEqual(r['proxies']['DIA'].get('matched_direction_agree',0),0)
        self.assertEqual(r['groups']['universe']['strict_prequote_complete'],0)
        self.assertEqual(r['groups']['universe']['only_dia_gap_native_pair_headroom'],8)
        self.assertEqual(r['groups']['universe']['sole_missing_input_slots'],{'benchmark_gap':8})
        self.assertNotIn(t,m['DIA'])

    def test_other_missing_inputs_not_counted_as_headroom(self):
        f,m,n,t=self.sample(25)
        m['DIA'].pop(t)
        m['AAA'].pop(t)
        n['BBB'].pop(t-4*M)
        f['volumes']['CCC'][0][4]=None
        r=self.audit(f,m,n,t)['groups']['universe']
        self.assertEqual(r['only_dia_gap_native_pair_headroom'],5)
        self.assertEqual(r['multiple_missing_inputs'],3)
        self.assertEqual(r['strict_prequote_complete'],0)
        self.assertEqual(r['missing_input_slots'],
            {'benchmark_gap':8,'minute_gap':1,'native_volume_missing':1,'prior_volume_incomplete':1})

    def test_spy_continuity_cannot_use_dia_sensitivity(self):
        f,m,n,t=self.sample(25)
        m['DIA'].pop(t)
        m['SPY'].pop(t-M) # endpoints still present, continuity not
        r=self.audit(f,m,n,t)
        self.assertEqual(r['benchmark_windows']['other_proxy_missing'],1)
        self.assertEqual(r['benchmark_windows']['only_dia_missing'],0)
        self.assertEqual(r['groups']['universe']['only_dia_gap_native_pair_headroom'],0)
        self.assertEqual(r['proxies']['SPY']['matched_direction_agree'],1)

    def test_native_disagreement_observed_not_imputed(self):
        f,m,n,t=self.sample(25)
        n['DIA'][t-4*M]=bar(c=9)
        r=self.audit(f,m,n,t)
        self.assertEqual(r['proxies']['DIA']['matched_direction_disagree'],1)
        self.assertEqual(r['proxies']['DIA']['matched_close_difference'],1)
        self.assertEqual(r['benchmark_windows']['matched_advancing_count_disagree'],1)
        self.assertEqual(r['groups']['universe']['strict_prequote_complete'],8)
        self.assertEqual(r['groups']['universe']['only_dia_gap_native_pair_headroom'],0)

    def test_sip_prior_unknown_not_relabeled(self):
        f,m,n,t=self.sample(25)
        r=self.audit(f,m,n,t,'sip')['groups']['universe']
        self.assertEqual(r['prior_unavailable'],8)
        self.assertEqual(r['strict_prequote_complete'],0)
        self.assertEqual(r['price_native_market_peer_complete'],8)
        self.assertEqual(r['sole_missing_input_slots'],{'prior_volume_unavailable':8})
        m['DIA'].pop(t)
        r=self.audit(f,m,n,t,'sip')['groups']['universe']
        self.assertEqual(r['only_dia_gap_native_pair_headroom'],0)
        self.assertEqual(r['multiple_missing_inputs'],8)

    def test_partial_native_and_future_bar_rejected(self):
        f,m,n,t=self.sample(25)
        n['DIA'][t+M]=bar()
        with self.assertRaisesRegex(ValueError,'Native map'):
            self.audit(f,m,n,t)
        n['DIA'].pop(t+M)
        m['DIA'][t+M]=bar()
        with self.assertRaisesRegex(ValueError,'Minute map'):
            self.audit(f,m,n,t)

    def test_zero_boundary_is_not_a_complete_screen(self):
        f,m,n,t=self.sample(20)
        r=self.audit(f,m,n,t)
        self.assertEqual(r['entry_decisions'],0)
        self.assertEqual(r['groups']['universe']['slots'],0)

    def test_regular_and_shortened_entry_windows(self):
        f,m,n,t=self.sample(390)
        r=self.audit(f,m,n,t)
        self.assertEqual(r['entry_decisions'],64)
        self.assertEqual(r['status'],'closed')
        f,m,n,t=self.sample(210)
        f['window']=dict(f['window'],close=(T+210*M).isoformat(),
                         entry_end=(T+165*M).isoformat())
        r=self.audit(f,m,n,t)
        self.assertEqual(r['entry_decisions'],28)
        self.assertEqual(r['status'],'closed')
