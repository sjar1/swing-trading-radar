import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import frozen,T,M,bar
import bot2_dia_quote_clock as q

S=timedelta(seconds=1)

def fixture(up=3,down=2,with_dia=False):
    f=frozen();f['prior'].sort()
    names=['AAA']+['B'+chr(65+i)+'A' for i in range(up+down)]
    f['volumes']={s:[[10000]*78 for _ in range(14)] for s in names}
    d=q.plan(f)[0][0]; n=int((d-T)/M)
    def stock(c,o=None):return bar(c,c if o is None else o,5000)
    data={s:{T+i*M:stock(20 if s=='AAA' else 30) for i in range(n)} for s in names}
    data['AAA'][d-M]=stock(21,20)
    for i,s in enumerate(names[1:]):
        data[s][d-M]=stock(31 if i<up else 29)
    for s in q.OTHERS:
        data[s]={T+i*M:stock(100+i*.002) for i in range(n)}
    data['DIA']={T+i*M:stock(500+i*.002) for i in range(n)} if with_dia else {}
    native={s:{T+i*M:stock(20) for i in range(0,n,5)} for s in data}
    return f,d,data,native

def receipt(t,bid,ask=None):
    return {'feed':'iex','symbol':'DIA','endpoint':'/v2/stocks/quotes/latest',
      'requested_at':(t-3*S).isoformat(),'received_at':(t-S).isoformat(),
      'quote':{'t':(t-2*S).isoformat(),'bp':bid,'ap':bid+.01 if ask is None else ask,'bs':100,'as':100}}

class QuoteClockTests(unittest.TestCase):
    def test_full_plan_no_duplicate_requests(self):
        f=frozen();f['prior'].sort(); ds,anchors=q.plan(f)
        self.assertEqual(len(ds),64)
        self.assertEqual(len(anchors),67)
        self.assertEqual(set(anchors),{t for d in ds for t in (d-15*M,d)})
    def test_bounded_diagnostic_times_never_strategy(self):
        f,d,data,native=fixture();c=q.QuoteClock(f,diagnostic_decisions=[d,d+5*M])
        self.assertEqual(len(c.anchors),4)
        with self.assertRaises(ValueError):q.shadow_boundary(f,data,native,c,d)
        with self.assertRaises(ValueError):q.QuoteClock(f,diagnostic_decisions=[d,d+5*M,d+10*M])
        with self.assertRaises(ValueError):q.QuoteClock(f,diagnostic_decisions=[T+390*M])
    def test_fresh_up_and_down(self):
        f,d,_,_=fixture()
        for last,expected in ((501,1),(499,-1)):
            c=q.QuoteClock(f)
            self.assertEqual(c.record(d-15*M,receipt(d-15*M,500)),'fresh')
            self.assertEqual(c.record(d,receipt(d,last)),'fresh')
            self.assertEqual(c.pair(d)['sign'],expected)
    def test_overlap_abstains(self):
        f,d,_,_=fixture(); c=q.QuoteClock(f)
        c.record(d-15*M,receipt(d-15*M,500,500.05));c.record(d,receipt(d,500.02,500.06))
        self.assertEqual(c.pair(d)['status'],'overlap_unknown')
        self.assertIsNone(c.pair(d)['sign'])
    def test_late_historical_stale_and_future_rejected(self):
        f,d,_,_=fixture()
        for modify in ('received_at','requested_at','event_stale','event_future'):
            c=q.QuoteClock(f);r=receipt(d,500)
            if modify=='received_at':r[modify]=(d+S).isoformat()
            if modify=='requested_at':r[modify]=(d-6*S).isoformat()
            if modify=='event_stale':r['quote']['t']=(d-6*S).isoformat()
            if modify=='event_future':r['quote']['t']=d.isoformat()
            self.assertEqual(c.record(d,r),'late_or_stale')
    def test_invalid_and_wide(self):
        f,d,_,_=fixture()
        for bid,ask,status in ((500,499,'invalid'),(500,502,'wide'),(0,1,'invalid')):
            c=q.QuoteClock(f);self.assertEqual(c.record(d,receipt(d,bid,ask)),status)
    def test_one_attempt_no_repair_by_later_read(self):
        f,d,_,_=fixture();c=q.QuoteClock(f)
        c.record(d,None)
        with self.assertRaises(ValueError):c.record(d,receipt(d,500))
        self.assertEqual(c.pair(d)['status'],'missing_pair')
    def test_wrong_source_and_scope(self):
        f,d,_,_=fixture();c=q.QuoteClock(f)
        with self.assertRaises(ValueError):c.record(d,dict(receipt(d,500),feed='delayed_sip'))
        with self.assertRaises(ValueError):c.record(d+S,receipt(d,500))
    def test_capture_exact_readonly_path(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);calls=[]
        ticks=iter([d-3*S,d-S])
        def get(path):
            calls.append(path);return {'quotes':{'DIA':receipt(d,500)['quote']}}
        self.assertEqual(c.capture_anchor(d,get=get,now=lambda:next(ticks)),'fresh')
        self.assertEqual(calls,['/v2/stocks/quotes/latest?symbols=DIA&feed=iex'])
        self.assertEqual(c.coverage()['endpoint_status']['fresh'],1)
        self.assertEqual(c.coverage()['endpoint_status']['unobserved'],66)
    def test_missed_window_no_request(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);calls=[]
        def get(path):calls.append(path)
        self.assertEqual(c.capture_anchor(d,get=get,now=lambda:d-6*S),'not_due')
        self.assertEqual(c.capture_anchor(d,get=get,now=lambda:d),'missed_window')
        self.assertEqual(calls,[])
    def test_late_response_no_retries(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);ticks=iter([d-3*S,d+S])
        self.assertEqual(c.capture_anchor(d,get=lambda _: {'quotes':{'DIA':receipt(d,500)['quote']}},now=lambda:next(ticks)),'late_or_stale')
        with self.assertRaises(ValueError):c.capture_anchor(d,get=lambda _: None,now=lambda:d-S)
    def test_single_worker_virtual_full_session(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);current=[c.anchors[0]-10*S];calls=[]
        def now():return current[0]
        def pause(seconds):current[0]+=timedelta(seconds=seconds)
        def get(path):
            calls.append(path);current[0]+=S
            return {'quotes':{'DIA':dict(t=(current[0]-S).isoformat(),bp=500+len(calls)*.02,ap=500.01+len(calls)*.02,bs=100,**{'as':100})}}
        result=c.run_session(get=get,now=now,pause=pause)
        self.assertEqual(len(calls),67)
        self.assertEqual(result['endpoint_status']['fresh'],67)
        self.assertEqual(result['pair_status']['separated'],64)
        self.assertEqual(result['orders_submitted'],0)
    def test_worker_stops_on_throttle_without_further_requests(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);calls=[];current=c.anchors[0]-4*S
        class Throttle(Exception):code=429
        def get(path):calls.append(path);raise Throttle()
        result=c.run_session(get=get,now=lambda:current,pause=lambda _:self.fail('unexpected wait'))
        self.assertEqual(len(calls),1)
        self.assertEqual(result['endpoint_status']['access_or_throttle_stop'],1)
        self.assertEqual(result['endpoint_status']['not_requested_halted'],66)
    def test_worker_does_not_retry_early_missed_windows(self):
        f,d,_,_=fixture();c=q.QuoteClock(f);calls=[]
        # After session: all windows missed and no provider GET is made.
        r=c.run_session(get=lambda p:calls.append(p),now=lambda:c.anchors[-1]+S,pause=lambda _:self.fail('unexpected wait'))
        self.assertEqual(calls,[]);self.assertEqual(r['endpoint_status']['missed_window'],67)
    def test_quote_resolves_pattern_without_fabricating_trade_bar(self):
        f,d,data,native=fixture();c=q.QuoteClock(f)
        c.record(d-15*M,receipt(d-15*M,500));c.record(d,receipt(d,501))
        before=copy.deepcopy(data)
        r=q.shadow_boundary(f,data,native,c,d)
        self.assertGreater(r['counts'].get('quote_resolved_prequote',0),0)
        self.assertEqual(data,before)
        self.assertFalse(r['execution_admitted']);self.assertEqual(r['orders_submitted'],0)
    def test_quote_free_invariant_pattern(self):
        f,d,data,native=fixture(up=3,down=3);c=q.QuoteClock(f)
        r=q.shadow_boundary(f,data,native,c,d)
        self.assertGreater(r['counts'].get('invariant_prequote',0),0)
        self.assertEqual(r['counts'].get('quote_resolved_prequote',0),0)
    def test_existing_dia_not_overridden(self):
        f,d,data,native=fixture(with_dia=True);c=q.QuoteClock(f)
        c.record(d-15*M,receipt(d-15*M,500));c.record(d,receipt(d,499))
        r=q.shadow_boundary(f,data,native,c,d)
        self.assertGreater(r['counts'].get('exact_control_prequote',0),0)
        self.assertEqual(r['counts'].get('quote_resolved_prequote',0),0)
    def test_no_peer_bypass(self):
        f,d,data,native=fixture();c=q.QuoteClock(f)
        c.record(d-15*M,receipt(d-15*M,500));c.record(d,receipt(d,501))
        del data['BAA'][d-M];del data['BBA'][d-M]
        r=q.shadow_boundary(f,data,native,c,d)
        self.assertEqual(r['counts'].get('quote_resolved_prequote',0),0)
        self.assertGreater(r['counts'].get('other_data_veto',0),0)
    def test_no_other_benchmark_bypass(self):
        f,d,data,native=fixture();c=q.QuoteClock(f)
        del data['SPY'][d-M]
        r=q.shadow_boundary(f,data,native,c,d)
        self.assertIn('other_benchmark_missing',r['counts'])
    def test_no_after_decision_input(self):
        f,d,data,native=fixture();c=q.QuoteClock(f)
        data['AAA'][d]=bar(20)
        with self.assertRaises(ValueError):q.shadow_boundary(f,data,native,c,d)
    def test_no_wrong_frozen_clock(self):
        f,d,data,native=fixture();c=q.QuoteClock(f)
        f['volumes']['AAA'][0][0]+=1
        with self.assertRaises(ValueError):q.shadow_boundary(f,data,native,c,d)

class ArchiveTests(unittest.TestCase):
    def archive(self):
        from test_bot2_entry_window_review import fixture,auditrow
        r=fixture(dia=True)
        for g in auditrow(r)['groups'].values():g['missing_input_patterns']={'benchmark_gap':g['slots']}
        r['dia_recovery_paths']={'status':'ok','data':dict(through=r['through'],feed='iex',eligible_decisions=1,sampled_decisions=1,
            quote_comparison={'iex_pair_missing':dict(sampled=1,quote_pair_fresh=1,sip_sign_agree=1,dia_only_context_headroom=1)})}
        return r
    def test_optimistic_ceiling_not_trade(self):
        r=q.archive_ceiling(self.archive())
        self.assertEqual(r['groups']['universe']['all_benchmark_repaired'],500)
        self.assertEqual(r['groups']['universe']['control'],0)
        self.assertIsNone(r['actual_live_pairs'])
        self.assertIsNone(r['trade_outcomes'])
    def test_inconsistent_aggregate_rejected(self):
        r=self.archive()
        r['dia_recovery_paths']['data']['quote_comparison']['iex_pair_missing']['sip_sign_disagree']=1
        with self.assertRaises(ValueError):q.archive_ceiling(r)
    def test_non_research_rejected(self):
        r=self.archive();r['orders_submitted']=1
        with self.assertRaises(ValueError):q.archive_ceiling(r)
    def test_not_pool_band_and_midpoint(self):
        r=self.archive();r['peer_quote_recovery']={'status':'ok','data':{'capture':{'sampled_boundaries':1},'evaluation':{'dia_joint_context':dict(only_dia_missing=1,fresh_quote_pair=1,band_direction=1,band_reference_agree=1)}}}
        a=q.archive_ceiling(r)
        self.assertEqual(a['historical_nonoverlap_quote_sample']['band_direction'],1)
        self.assertEqual(a['historical_midpoint_missing_DIA']['quote_pair_fresh'],1)
        self.assertIsNone(a['actual_live_pairs'])

if __name__=='__main__':unittest.main()
