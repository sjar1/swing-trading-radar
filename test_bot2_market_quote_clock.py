import copy
import unittest
from datetime import timedelta
from urllib.parse import parse_qs,urlparse
from test_bot2_expansion import frozen,T,M,SYM,bar
import bot2_market_quote_clock as q

S=timedelta(seconds=1)
def fixture():
    f=frozen();f['prior'].sort();return f
def quotes(stamp,syms,bid):
    return {s:dict(t=(stamp-2*S).isoformat(),bp=bid,ap=bid+.01,bs=100,**{'as':100}) for s in syms}
def receipt(stamp,batch,values):
    return dict(feed='iex',path=q._path(batch),requested_at=stamp-4*S,received_at=stamp-S,quotes=values)
def fill(clock,stamp,bid,subset=None):
    for b in clock.batches:
        clock.record(stamp,b,receipt(stamp,b,quotes(stamp,[s for s in b if subset is None or s in subset],bid)))

class MarketQuoteClockTests(unittest.TestCase):
    def test_frozen_full_plan(self):
        f=fixture();c=q.MarketQuoteClock(f)
        self.assertEqual((len(c.decisions),len(c.anchors),len(c.batches)),(64,67,6))
        self.assertEqual(c.batches[0],q.BENCHMARKS)
        self.assertEqual([len(b) for b in c.batches],[4,100,100,100,100,100])
        names=[s for b in c.batches for s in b]
        self.assertEqual(len(names),len(set(names)))
        self.assertEqual(c.coverage()['planned_requests'],402)
        self.assertEqual(set(c.anchors),{t for d in c.decisions for t in (d-15*M,d)})
    def test_roster_bound_and_foreign(self):
        f=fixture();f['volumes']['DIA']=f['volumes'].pop(SYM[0])
        with self.assertRaises(ValueError):q.MarketQuoteClock(f)
        f=fixture();f['volumes']['X?A']=f['volumes'].pop(SYM[0])
        with self.assertRaises(ValueError):q.MarketQuoteClock(f)
    def test_all_pairs_up_and_aggregate_no_symbols(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        fill(c,d-15*M,10);fill(c,d,11)
        a=q.quote_only(f,c,d)
        self.assertEqual(a['universe']['full_market_observed'],500)
        self.assertEqual(a['universe']['target_counts']['gate_pass'],500)
        self.assertEqual(a['quality_cohort']['target_counts']['gate_pass'],26)
        self.assertEqual(a['universe']['thresholds']['65']['gate_and_pass'],500)
        self.assertTrue(a['dia_direction_known'])
        self.assertFalse(a['execution_admitted'])
        self.assertNotIn(SYM[0],str(a))
    def test_cohort_does_not_replace_full_roster(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        selected=set(q.cohort.rank(f))
        fill(c,d-15*M,10,selected);fill(c,d,11,selected)
        a=q.quote_only(f,c,d)
        self.assertEqual(a['quality_cohort']['full_market_observed'],26)
        self.assertEqual(a['quality_cohort']['full_market_symbols'],500)
        self.assertEqual(a['quality_cohort']['target_counts']['gate_fail'],26)
        self.assertEqual(a['quality_cohort']['thresholds']['50']['identified_unknown'],26)
    def test_exact_gate_target_exclusion(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        selected=set(SYM[:375])
        fill(c,d-15*M,10,selected);fill(c,d,11,selected)
        a=q.quote_only(f,c,d)['universe']
        self.assertEqual(a['target_counts']['gate_pass'],125)
        self.assertEqual(a['target_counts']['gate_fail'],375)
        self.assertEqual(a['additional_distinct_for_all_targets'],1)
    def test_overlap_unknown_and_missing_distinguished(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        fill(c,d-15*M,10);fill(c,d,10)
        self.assertEqual(q.quote_only(f,c,d)['universe']['full_market_observed'],0)
        self.assertEqual(c.coverage()['endpoint_status']['fresh'],1008)
    def test_bad_receipt_rejection_consumes_batch(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0];b=c.batches[0]
        r=receipt(d,b,quotes(d,b,100));r['feed']='delayed_sip'
        with self.assertRaises(ValueError):c.record(d,b,r)
        with self.assertRaises(ValueError):c.record(d,b,receipt(d,b,quotes(d,b,100)))
        self.assertIsNone(c.band(d,'DIA'))
    def test_late_historical_and_future(self):
        for mode in ('late_receipt','early_request','stale_event','future_event'):
            f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0];b=c.batches[0]
            r=receipt(d,b,quotes(d,b,100))
            if mode=='late_receipt':r['received_at']=d
            if mode=='early_request':r['requested_at']=d-6*S
            if mode=='stale_event':r['quotes']['DIA']['t']=(d-6*S).isoformat()
            if mode=='future_event':r['quotes']['DIA']['t']=d.isoformat()
            c.record(d,b,r);self.assertIsNone(c.band(d,'DIA'))
    def test_foreign_payload_rejected_and_no_retry(self):
        c=q.MarketQuoteClock(fixture());d=c.decisions[0];b=c.batches[0]
        c.record(d,b,receipt(d,b,quotes(d,['DIA','BAD'],100)))
        self.assertEqual(c.coverage()['endpoint_status']['invalid_payload'],4)
        self.assertIsNone(c.band(d,'DIA'))
        with self.assertRaises(ValueError):c.record(d,b,None)
    def test_wide_crossed_and_zero_size(self):
        c=q.MarketQuoteClock(fixture());d=c.decisions[0];b=c.batches[0];r=receipt(d,b,quotes(d,b,100))
        r['quotes']['DIA']['ap']=101;r['quotes']['IWM']['ap']=99;r['quotes']['QQQ']['bs']=0
        c.record(d,b,r);v=c.coverage()['endpoint_status']
        self.assertEqual((v['wide'],v['invalid'],v['fresh']),(1,2,1))
    def test_virtual_full_session_request_budget(self):
        c=q.MarketQuoteClock(fixture());current=[c.anchors[0]-10*S];calls=[]
        def now():return current[0]
        def pause(seconds):current[0]+=timedelta(seconds=seconds)
        def get(path):
            calls.append(path);current[0]+=timedelta(seconds=.5)
            p=parse_qs(urlparse(path).query);self.assertEqual(p['feed'],['iex'])
            return {'quotes':{s:dict(t=current[0].isoformat(),bp=100,ap=100.01,bs=1,**{'as':1}) for s in p['symbols'][0].split(',')}}
        out=c.run_session(get=get,now=now,pause=pause)
        self.assertEqual((len(calls),out['injected_requests'],out['recorded_batches']),(402,402,402))
        self.assertEqual(out['endpoint_status']['fresh'],67*504)
        self.assertEqual(out['endpoint_status']['unobserved'],0)
    def test_slow_sequential_never_backfills(self):
        c=q.MarketQuoteClock(fixture());d=c.anchors[0];now=[d-5*S];calls=[]
        def get(path):
            calls.append(path);now[0]+=2*S
            return {'quotes':{}}
        for b in c.batches:c.capture(d,b,get=get,now=lambda:now[0])
        self.assertEqual(len(calls),3)
        self.assertEqual(c.coverage()['endpoint_status']['missed_window'],300)
        self.assertEqual(c.coverage()['endpoint_status']['late_or_stale'],100)
    def test_throttle_halts_session(self):
        c=q.MarketQuoteClock(fixture());d=c.anchors[0];now=[d-4*S];calls=[]
        class Throttle(Exception):code=429
        def get(path):calls.append(path);raise Throttle
        out=c.run_session(get=get,now=lambda:now[0],pause=lambda x:None)
        self.assertEqual(len(calls),1)
        self.assertEqual(out['endpoint_status']['access_or_throttle_stop'],4)
        self.assertEqual(out['endpoint_status']['not_requested_halted'],67*504-4)
    def test_parallel_wave_gates_and_throttle(self):
        from threading import Barrier
        c=q.MarketQuoteClock(fixture());d=c.anchors[0];calls=[];barrier=Barrier(3)
        class Throttle(Exception):code=429
        def get(path):
            calls.append(path);barrier.wait(timeout=3)
            if 'DIA' in path:raise Throttle
            return {'quotes':{}}
        c.capture_wave(d,c.batches[:3],get=get,now=lambda:d-4*S)
        self.assertEqual(len(calls),3)
        c.capture_wave(d,c.batches[3:],get=get,now=lambda:d-2*S)
        self.assertEqual(len(calls),3)
        self.assertEqual(c.coverage()['endpoint_status']['access_or_throttle_stop'],4)
        self.assertEqual(c.coverage()['endpoint_status']['not_requested_halted'],300)
        with self.assertRaises(ValueError):c.capture_wave(d,c.batches[:4],get=get,now=lambda:d-4*S)
    def test_parallel_receipts_independently_timed(self):
        c=q.MarketQuoteClock(fixture());d=c.anchors[0]
        def get(path):
            syms=parse_qs(urlparse(path).query)['symbols'][0].split(',')
            return {'quotes':{s:dict(t=(d-3*S).isoformat(),bp=100,ap=100.01,bs=1,**{'as':1}) for s in syms}}
        c.capture_wave(d,c.batches[:3],get=get,now=lambda:d-2*S)
        self.assertEqual(c.coverage()['endpoint_status']['fresh'],204)
        c.capture_wave(d,c.batches[3:],get=get,now=lambda:d)
        self.assertEqual(c.coverage()['endpoint_status']['missed_window'],300)
        self.assertEqual(c.coverage()['injected_requests'],3)
    def test_snapshot_identity(self):
        f=fixture();c=q.MarketQuoteClock(f);f=copy.deepcopy(f);f['volumes'][SYM[0]][0][0]=123
        with self.assertRaises(ValueError):q.quote_only(f,c,c.decisions[0])
    def test_joint_research_headroom_keeps_stock_gates(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        names=set(SYM)|set(q.BENCHMARKS);minute={s:{} for s in names};native={s:{} for s in names}
        for s in SYM[:200]:minute[s]={d-16*M:bar(10),d-M:bar(11)}
        for s in SYM[:450]:native[s]={d-20*M:bar(10,10),d-5*M:bar(11,11)}
        for s in ('QQQ','SPY','IWM'):minute[s]={T+i*M:bar(100+i*.01) for i in range(25)}
        minute[SYM[0]]={T+i*M:bar(10+i*.04) for i in range(25)}
        native[SYM[0]]={d-20*M:bar(10.36),d-5*M:bar(10.96)}
        fill(c,d-15*M,100,{'DIA'});fill(c,d,101,{'DIA'})
        a=q.research_boundary(f,minute,native,c,d)
        self.assertFalse(a['exact_benchmark_complete']);self.assertTrue(a['hybrid_benchmark_complete'])
        self.assertFalse(a['bar_receipt_proven']);self.assertFalse(a['execution_admitted'])
        h=a['groups']['universe']['headroom']
        self.assertEqual(h['unrepaired_stock_input'],499)
        self.assertEqual(h['new_context'],1)
        self.assertEqual(h['hybrid_context_50pct_pass'],1)
        ref=dict(feed='sip',frozen_digest=c.snapshot_id,decision=d,published_at=d+15*M,directions={s:-1 for s in SYM})
        b=q.research_boundary(f,minute,native,c,d,reference=ref)
        self.assertEqual(b['groups']['universe']['headroom'],h)
        self.assertEqual(b['groups']['universe']['reference_risk']['50']['ref_fail_proxy_pass'],500)
        ref['published_at']=d+14*M
        with self.assertRaises(ValueError):q.research_boundary(f,minute,native,c,d,reference=ref)
        minute['QQQ']={}
        a=q.research_boundary(f,minute,native,c,d)
        self.assertFalse(a['hybrid_benchmark_complete'])
        self.assertEqual(a['groups']['universe']['headroom']['new_context'],0)
    def test_proxy_flip_stress_no_assumed_correctness(self):
        original={s:(1 if i<100 else None) for i,s in enumerate(SYM)}
        hybrid={s:(1 if i<260 else -1 if i<400 else None) for i,s in enumerate(SYM)}
        a=q.proxy_flip_stress(original,hybrid,SYM)
        self.assertEqual(a['0']['50']['pass'],500)
        self.assertEqual(a['5']['50']['unknown'],500)
        self.assertEqual(a['100']['50']['unknown'],500)
        with self.assertRaises(ValueError):q.proxy_flip_stress(original,dict(hybrid,**{SYM[0]:-1}),SYM)
    def test_stress_monotone_exhaustive(self):
        from itertools import product
        names=list('ABCDEFG')
        for v in product((None,-1,1),repeat=7):
            original=dict(zip(names,v));hybrid={s:1 if x is None else x for s,x in original.items()}
            a=q.proxy_flip_stress(original,hybrid,names)
            for k in ('50','60','65'):
                passes=[a[str(p)][k].get('pass',0) for p in (0,5,10,20,100)]
                fails=[a[str(p)][k].get('fail',0) for p in (0,5,10,20,100)]
                self.assertEqual(passes,sorted(passes,reverse=True))
                self.assertEqual(fails,sorted(fails,reverse=True))
    def test_archive_feasibility_checks_paired_bounds(self):
        from unittest.mock import patch
        f=fixture();parts={'original_present':{'expected_pairs':500,'both_fresh':100,
             'one_fresh':200,'neither_fresh':200,'band_abstain':40,'band_sip_agree':55,'band_sip_unknown':5},
             'original_missing':{}}
        data=dict(distinct={'observed':100,'expected':500},coverage={'target_gate_pass':0,
            'all_targets_gate_pass_boundaries':0,'target_slots':500},risk={},headroom={})
        labels=('original_minute','hybrid_range','quote_band_hybrid','range_or_quote_band','range_and_quote_band')
        groups=('universe','quality_cohort')
        v=dict(status='measured',session='2026-12-21',through=T.isoformat(),capture_status='partial',
            quote_pair_support={g:copy.deepcopy(parts) for g in groups},
            temporal_quote_detail={g:[dict(time=T.isoformat(),all={'both_fresh':100})] for g in groups},
            sampled={g:{mode:data for mode in labels} for g in groups})
        with patch('bot2_peer_market_review.review',return_value=v):
            a=q.archive_feasibility({},f,T)
            self.assertEqual(a['groups']['universe']['strict_quote_direction'],60)
            self.assertEqual(a['quote_only_pair_cap_by_boundary'][0]['even_perfect_quote_only_shortfall'],276)
            self.assertFalse(a['live_receipt_verified'])
            v['temporal_quote_detail']['universe'][0]['all']['both_fresh']=101
            with self.assertRaises(ValueError):q.archive_feasibility({},f,T)
    def test_future_bar_rejected(self):
        f=fixture();c=q.MarketQuoteClock(f);d=c.decisions[0]
        m={s:{} for s in set(SYM)|set(q.BENCHMARKS)};n=copy.deepcopy(m);m[SYM[0]][d]=bar()
        with self.assertRaises(ValueError):q.research_boundary(f,m,n,c,d)
if __name__=='__main__':unittest.main()
