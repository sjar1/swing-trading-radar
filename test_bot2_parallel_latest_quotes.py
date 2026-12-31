"""Synthetic and mocked transport tests; no credentials or network calls."""
from datetime import timedelta
from threading import Barrier, Lock
from urllib.parse import parse_qs,urlsplit
from unittest.mock import Mock,patch
import json
import unittest

from test_bot2_rolling_top50_review import frozen
from test_bot2_rolling_top50 import O,PUB,PRIOR,N,S
import bot2_parallel_latest_quotes as q
import bot2_data_capture as legacy

T=O+10*60*S

def names(path):
    return tuple(parse_qs(urlsplit(path).query)['symbols'][0].split(','))

def data(symbols,stamp):
    return {'quotes':{s:{'t':stamp.isoformat(),'bp':10,'ap':10.01,'bs':100,'as':100} for s in symbols}}

class Timeline:
    def __init__(self,p,durations=(.8,)*6,*,alter=None,event_age=1):
        self.now=T;self.p=p;self.durations=durations;self.calls=[];self.alter=alter
        self.event_age=event_age
    def clock(self):return self.now
    def get(self,path):
        i=q._paths(self.p).index(path)
        self.calls.append(i)
        self.now+=self.durations[i]*S
        d=data(names(path),self.now-self.event_age*S)
        return self.alter(i,d,self.now) if self.alter else d
    def wave(self,indices,fn):
        # Virtual parallel service clock; no actual latency measurement.
        start=self.now;end=start;rows=[]
        for i in indices:
            self.now=start;rows.append(fn(i));end=max(end,self.now)
        self.now=end
        return rows[::-1] # out-of-order completion/return is permitted

class ParallelQuoteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s=frozen();cls.p=q.plan(cls.s,PUB,PRIOR)
    def run_timeline(self,**kw):
        t=Timeline(self.p,**kw)
        r=q.capture(self.s,PUB,PRIOR,get=t.get,clock=t.clock,run_wave=t.wave)
        return t,r
    def test_identical_existing_request_plan(self):
        seen=[]
        def get(path):seen.append(path);return data(names(path),T-S)
        with patch.object(legacy.x.r,'historical_get',side_effect=get):
            legacy.quote_snapshot(sorted(self.s['volumes'])+list(legacy.P),self.p['cohort'],clock=lambda:T)
        self.assertEqual(tuple(seen),q._paths(self.p))
        self.assertEqual(tuple(map(len,self.p['batches'])),(100,100,100,100,74,30))
        self.assertEqual(set(self.p['batches'][-1]),set(self.p['cohort'])|set(q.BENCHMARKS))
    def test_actual_bounded_threads_and_priority_last(self):
        lock=Lock();barriers=[Barrier(3),Barrier(2)];active=0;peak=0;finished=set()
        def get(path):
            nonlocal active,peak
            i=q._paths(self.p).index(path)
            with lock:
                active+=1;peak=max(peak,active)
                if i>=3:self.assertTrue({0,1,2}<=finished)
                if i==5:self.assertTrue({3,4}<=finished)
            if i<5:barriers[0 if i<3 else 1].wait(timeout=3)
            with lock:active-=1;finished.add(i)
            return data(names(path),T-S)
        r=q.capture(self.s,PUB,PRIOR,get=get,clock=lambda:T)
        self.assertEqual(peak,3);self.assertEqual(finished,set(range(6)))
        self.assertEqual(r['status'],'complete_transport_snapshot')
        self.assertEqual(r['common_cutoff']['groups']['universe']['within_5s'],500)
        self.assertTrue(r['all_symbol_keys_received_before_deadline'])
        self.assertFalse(r['execution_admitted'])
    def test_virtual_service_duration_and_common_aging(self):
        t,r=self.run_timeline(durations=(.883789,.814185,.799654,.816535,.803789,.749464),event_age=4.0)
        self.assertEqual(t.calls,list(range(6)))
        self.assertAlmostEqual(r['elapsed_seconds'],2.449788,places=6)
        self.assertEqual(r['own_receipt']['universe']['within_5s'],500)
        self.assertEqual(r['common_cutoff']['groups']['universe']['within_5s'],200)
        self.assertEqual(r['common_cutoff']['groups']['quality_cohort']['within_5s'],26)
        self.assertEqual(r['common_fresh_5s_shortfall_to_376'],176)
        self.assertEqual(r['retries'],0)
        self.assertNotIn(N[0],json.dumps(r))
    def test_sparse_valid_response_retains_priority(self):
        def alter(i,d,now):
            if i==0:d['quotes'].pop(names(q._paths(self.p)[0])[0])
            return d
        t,r=self.run_timeline(alter=alter)
        self.assertEqual(t.calls,list(range(6)))
        self.assertEqual(r['status'],'partial_or_late_snapshot')
        self.assertTrue(r['all_received_before_deadline'])
        self.assertFalse(r['all_symbol_keys_received_before_deadline'])
        self.assertEqual(r['missing_or_late_symbol_keys'],1)
        self.assertEqual(r['common_cutoff']['groups']['universe']['counts']['missing'],1)
        self.assertEqual(r['own_receipt']['quality_cohort']['within_5s'],26)
    def test_future_quote_never_ages_into_valid(self):
        def alter(i,d,now):
            if i==0:next(iter(d['quotes'].values()))['t']=(now+.5*S).isoformat()
            return d
        _,r=self.run_timeline(alter=alter)
        self.assertEqual(r['own_receipt']['universe']['counts']['future'],1)
        self.assertEqual(r['common_cutoff']['groups']['universe']['counts']['future'],1)
    def test_malformed_quote_remains_invalid(self):
        def alter(i,d,now):
            if i==0:next(iter(d['quotes'].values()))['as']=0
            return d
        _,r=self.run_timeline(alter=alter)
        self.assertEqual(r['own_receipt']['universe']['counts']['invalid'],1)
        self.assertEqual(r['common_cutoff']['groups']['universe']['counts']['invalid'],1)
    def test_deadline_stops_next_wave(self):
        t,r=self.run_timeline(durations=(2,2,2,2,2,1))
        self.assertEqual(t.calls,[0,1,2,3,4])
        self.assertEqual(r['stop'],'deadline_elapsed')
        self.assertEqual(r['timely_batches'],3)
        self.assertEqual(r['missing_or_late_symbol_keys'],204)
        self.assertFalse(r['all_received_before_deadline'])
        self.assertIsNone(r['deadline_freshness'])
        self.assertEqual(r['own_receipt']['quality_cohort']['counts']['not_requested'],26)
    def test_throttle_no_retry_or_followup_wave(self):
        def alter(i,d,now):
            if i==1:raise q.QuoteReadError('data_http',429)
            return d
        t,r=self.run_timeline(alter=alter)
        self.assertEqual(t.calls,[0,1,2])
        self.assertEqual(r['stop'],'failed_or_unrequested_wave')
        self.assertEqual(r['batch_receipts'][1]['status'],'access_or_throttle_stop')
        self.assertFalse(r['all_received_before_deadline'])
    def test_foreign_name_stops(self):
        def alter(i,d,now):
            if i==0:d['quotes']['FOREIGN']={}
            return d
        t,r=self.run_timeline(alter=alter)
        self.assertEqual(t.calls,[0,1,2])
        self.assertEqual(r['batch_receipts'][0]['status'],'invalid_payload')
        self.assertFalse(r['all_received_before_deadline'])
    def test_bad_clock_and_preopen(self):
        t,r=self.run_timeline(durations=(-1,.8,.8,.8,.8,.8))
        self.assertEqual(r['common_cutoff']['status'],'unavailable')
        self.assertIsNone(r['common_fresh_5s_shortfall_to_376'])
        with self.assertRaises(ValueError):
            q.capture(self.s,PUB,PRIOR,get=Mock(),clock=lambda:O-S)
    def test_interwave_clock_regression(self):
        t=Timeline(self.p)
        def wave(indices,fn):
            if indices==(3,4):t.now-=.1*S
            return t.wave(indices,fn)
        r=q.capture(self.s,PUB,PRIOR,get=t.get,clock=t.clock,run_wave=wave)
        self.assertEqual(t.calls,[0,1,2,3,4])
        self.assertEqual(r['stop'],'invalid_wave_clock')
        self.assertIsNone(r['common_cutoff']['groups'])
        self.assertIsNone(r['deadline_freshness'])
    def test_transport_exact_get_only_no_redirect_or_retry(self):
        def create():return q.OneShotIEX('fake-key','fake-secret',self.s,PUB,PRIOR,data_only_verified=True)
        with self.assertRaises(ValueError):q.OneShotIEX('fake','fake',self.s,PUB,PRIOR)
        adapter=create();conn=Mock();resp=conn.getresponse.return_value
        resp.status=200;resp.read.return_value=b'{"quotes":{}}'
        path=q._paths(self.p)[0]
        with patch.object(q.http.client,'HTTPSConnection',return_value=conn) as make:
            self.assertEqual(adapter.read(path),{'quotes':{}})
            with self.assertRaises(q.QuoteReadError):adapter.read(path)
            with self.assertRaises(q.QuoteReadError):adapter.read('/v2/orders')
            make.assert_called_once()
            self.assertEqual(make.call_args.args,('data.alpaca.markets',))
            self.assertEqual(conn.request.call_args.args,('GET',path))
            conn.close.assert_called_once()
            other=create();resp.status=301
            with self.assertRaises(q.QuoteReadError):other.read(path)
            with self.assertRaises(q.QuoteReadError):other.read(q._paths(self.p)[1])
            self.assertEqual(make.call_count,2)
    def test_transport_invalid_or_oversized_body(self):
        path=q._paths(self.p)[0]
        for payload in (b'[]',b'invalid',b' '*(q.MAX_BYTES+1)):
            adapter=q.OneShotIEX('fake','fake',self.s,PUB,PRIOR,data_only_verified=True)
            conn=Mock();conn.getresponse.return_value.status=200
            conn.getresponse.return_value.read.return_value=payload
            with patch.object(q.http.client,'HTTPSConnection',return_value=conn):
                with self.assertRaises(q.QuoteReadError):adapter.read(path)
                with self.assertRaises(q.QuoteReadError):adapter.read(q._paths(self.p)[1])

if __name__=='__main__':unittest.main()
