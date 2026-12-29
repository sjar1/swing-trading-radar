import unittest
from datetime import timedelta
from unittest.mock import Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from bot2_moomoo_rest_benchmark_pilot import (BenchmarkREST,collect,parse_rows,coverage,union_bounds,
    OPEN,CLOSE,M,NAMES,QUERY,ZERO,BENCHMARKS,DAY,STREAM,MORNING)

def quota(used=0):return dict(ret_code=0,data=dict(total=300,used=used,remaining=300-used))
def row(s,t,**kwargs):
    r=dict(code='US.'+s,time_key=int(t.timestamp()*1000),date=int(DAY.strftime('%Y%m%d')),
           open_price=10,high_price=11,low_price=9,close_price=10.5,volume=100)
    r.update(kwargs);return r
def payload(rows):return dict(ret_code=0,data=dict(kline_list=rows))

class Clock:
    def __init__(self,t=OPEN+160*M):self.t=t;self.start=t
    def now(self):return self.t
    def mono(self):return (self.t-self.start).total_seconds()
    def sleep(self,s):self.t+=timedelta(seconds=s)

class TestRestBenchmark(unittest.TestCase):
    def test_exact_get_allowlist(self):
        r=BenchmarkREST('a'*32,Ed25519PrivateKey.generate(),provider_quote_only_verified=True)
        self.assertEqual(tuple(r._requests),NAMES)
        self.assertEqual(len(r._requests),10)
        for n,p in r._requests.items():
            self.assertEqual(p.method,'GET')
            if n.startswith('round'):self.assertEqual(p.query,QUERY);self.assertTrue(p.path.endswith('/cur-kline'))
        with self.assertRaises(Exception):r.read('history_quota')
        with self.assertRaises(Exception):r.read('orders')
    def run_fake(self,used=0,after=0,fail=None,revise=False,missing=None):
        c=Clock();calls=[]
        class R:
            def read(_,n):
                calls.append(n);c.sleep(1.5)
                if n==fail:raise RuntimeError('PRIVATE')
                if n=='subscription_before':return quota(used)
                if n=='subscription_after':return quota(after)
                s=n.split('_')[-1];num=int((c.t-OPEN)/M)
                rows=[row(s,OPEN+i*M) for i in range(num+1)]
                if s==missing:rows=[]
                if revise and n=='round_2_DIA':rows[10]['volume']=101
                return payload(rows)
        return collect(R(),clock=c.now,monotonic=c.mono,sleep=c.sleep),calls
    def test_complete_two_rounds_and_earlier_windows(self):
        r,calls=self.run_fake()
        self.assertEqual(tuple(calls),NAMES);self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['rest_attempted'],10);self.assertFalse(r['admitted_for_execution'])
        self.assertEqual(r['subscriptions_created'],0)
        self.assertEqual(r['subscription_before'],ZERO);self.assertEqual(r['subscription_after'],ZERO)
        for m in ('open_label','close_label'):
            for k,n in [('morning_55',55),('stream_5',5),('elapsed',159)]:
                x=r['windows'][k]['modes'][m]['benchmarks']['DIA']
                self.assertEqual(x['stable'],n);self.assertEqual(x['not_stable'],0)
            self.assertEqual(r['morning_dia_iex_union_bounds'][m]['increment_min'],35)
    def test_nonzero_quota_stops_only_first(self):
        r,calls=self.run_fake(used=34)
        self.assertEqual(calls,['subscription_before']);self.assertEqual(r['status'],'previous_quota_not_restored')
        self.assertNotIn('windows',r)
    def test_failure_no_retry_and_missing_explicit(self):
        r,calls=self.run_fake(fail='round_2_DIA')
        self.assertEqual(calls,list(NAMES[:6]));self.assertEqual(r['status'],'stopped_or_unavailable')
        self.assertNotIn('PRIVATE',str(r));self.assertEqual(r['rest_successful'],5)
        self.assertEqual(r['windows']['morning_55']['modes']['open_label']['benchmarks']['DIA']['only_round1'],55)
    def test_post_quota_failure_and_revision(self):
        r,_=self.run_fake(after=2,revise=True,missing='IWM')
        self.assertEqual(r['status'],'post_quota_unverified')
        x=r['windows']['morning_55']['modes']['open_label']['benchmarks']
        self.assertEqual(x['DIA']['revised'],1);self.assertEqual(x['DIA']['stable'],54)
        self.assertEqual(x['IWM']['missing_both'],55)
    def test_forming_duplicate_and_malformed_excluded(self):
        a=OPEN+4*M+timedelta(seconds=10)
        rows=[row('DIA',OPEN),row('DIA',OPEN+M),row('DIA',OPEN+M),
            row('DIA',OPEN+2*M,volume=0),row('DIA',OPEN+3*M),row('DIA',OPEN+4*M),
            row('DIA',OPEN+5*M)]
        x,c=parse_rows(payload(rows),'DIA',a)
        self.assertEqual(set(x),{OPEN,OPEN+3*M});self.assertEqual(c['duplicates'],1)
        self.assertEqual(c['latest_excluded'],1);self.assertEqual(c['future_excluded'],1)
        x,c=parse_rows(payload([row('SPY',OPEN)]),'DIA',a)
        self.assertEqual(x,{});self.assertEqual(c['status'],'wrong_symbol_or_row')
    def test_wrong_date_fraction_volume_no_price(self):
        a=OPEN+4*M
        x,c=parse_rows(payload([row('DIA',OPEN,date=20261228),row('DIA',OPEN+M,volume=1.5),
            row('DIA',OPEN+2*M,open_price=None),row('DIA',OPEN+3*M)]),'DIA',a)
        self.assertEqual(x,{});self.assertEqual(c['invalid_value'],3)
    def test_union_count_bounds(self):
        self.assertEqual(union_bounds(55,20,30),dict(union_min=30,union_max=50,increment_min=10,increment_max=30,price_agreement_verified=False))
        self.assertEqual(union_bounds(55,20,55)['increment_max'],35)
        with self.assertRaises(ValueError):union_bounds(55,20,56)
    def test_end_of_session_fail_closed(self):
        c=Clock(CLOSE-2*M);r=Mock()
        a=collect(r,clock=c.now,monotonic=c.mono,sleep=c.sleep)
        self.assertEqual(a['status'],'outside_authorized_window');r.read.assert_not_called()
if __name__=='__main__':unittest.main()
