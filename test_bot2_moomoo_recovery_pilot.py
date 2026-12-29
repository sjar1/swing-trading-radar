from datetime import timedelta
import json
import unittest
from unittest.mock import Mock,patch
from test_bot2_moomoo_stream_pilot import (fixture,perms,quota,snap,Clock,FakeSocket,
    APPKEY,KEY,A,O,C,SEC)
from websockets.protocol import State

class OpenFakeSocket(FakeSocket):
    @property
    def state(self):return State.CLOSED if self.closed else State.OPEN
from bot2_moomoo_stream_pilot import verified_frozen
from bot2_moomoo_recovery_pilot import RecoveryREST,collect,observe,REST_MAX
from bot2_ranked_data_challenger import batches,select_snapshot_pool,stream_plan
from bot2_moomoo_bounded_review import benchmark_book_plan,M
from bot2_moomoo_readonly import BENCHMARKS,code,NY
from test_bot2_moomoo_stream_review import kline,ms


class RecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw,cls.meta=fixture();cls.plan=verified_frozen(raw,cls.meta)
        a,_=batches(cls.plan)
        sel=select_snapshot_pool(cls.plan,[dict(requested=a,received_at=A.isoformat(),payload=snap(a,A))],A+SEC)
        cls.full=stream_plan(cls.plan,sel,300);cls.proposal=benchmark_book_plan(cls.full)

    def test_allowlist_and_34_units(self):
        r=RecoveryREST(APPKEY,KEY,self.plan,provider_quote_only_verified=True)
        self.assertEqual(len(r._requests),REST_MAX)
        self.assertTrue(all(x.path.startswith('/api/v1.0/quote/') for x in r._requests.values()))
        self.assertEqual(sum(x.path.endswith('/cur-kline') for x in r._requests.values()),8)
        self.assertTrue(all(x.query=='num=20&ktype=1&autype=0&extended_time=0' for x in r._requests.values() if x.path.endswith('/cur-kline')))
        self.assertEqual(len(self.proposal['kline']),30)
        self.assertEqual(self.proposal['order_book'],[code(s) for s in BENCHMARKS])
        with self.assertRaises(Exception):r.read('orders')
        with self.assertRaises(ValueError):observe(APPKEY,KEY,self.full,O,C,open_socket=Mock())

    def test_quota_checked_first_and_only_if_not_restored(self):
        clock=Clock();mock=Mock()
        rest=Mock();rest.read.return_value=quota(used=60)
        out=collect(rest,APPKEY,KEY,self.plan,self.meta,clock=clock,monotonic=clock.mono,observer=mock)
        self.assertEqual(out['status'],'previous_quota_not_restored')
        self.assertEqual(out['rest_attempted'],1)
        rest.read.assert_called_once_with('subscription_quota');mock.assert_not_called()
        self.assertFalse(out['previous_quota_restored'])

    def test_quota_error_stops_one_request(self):
        clock=Clock();rest=Mock();rest.read.side_effect=RuntimeError('PRIVATE')
        mock=Mock();out=collect(rest,APPKEY,KEY,self.plan,self.meta,clock=clock,monotonic=clock.mono,observer=mock)
        self.assertEqual(out['status'],'previous_quota_unavailable')
        self.assertEqual(out['failed_request'],'subscription_quota')
        self.assertNotIn('PRIVATE',json.dumps(out))
        self.assertEqual(out['rest_attempted'],1);mock.assert_not_called()

    def test_complete_zero_data_window_and_cleanup(self):
        clock=Clock();sock=OpenFakeSocket(clock)
        r,red=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
        self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(sock.sent,['auth','subscribe','remove_session'])
        self.assertTrue(r['cleanup_ack']);self.assertTrue(r['connection_closed'])
        self.assertTrue(red.continuity)
        self.assertEqual(r['receipt']['reached_minute_boundaries'],5)
        self.assertEqual(r['receipt']['actual_receipt']['labels']['open_label']['eligible_completed_windows'],150)
        self.assertEqual(r['receipt']['actual_receipt']['labels']['open_label']['candidate_post_close'],0)
        self.assertEqual(r['receipt']['actual_receipt']['expected_explicit_venue_symbols'],4)

    def test_failed_partial_sub_removes_only_own_session(self):
        for skip,auth_error,expected in ((True,False,['auth','subscribe','remove_session']),(False,True,['auth'])):
            clock=Clock();sock=OpenFakeSocket(clock,skip,auth_error)
            r,red=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
            self.assertEqual(sock.sent,expected)
            self.assertFalse(r['subscription_confirmed']);self.assertTrue(r['connection_closed'])
            self.assertEqual(r['status'],'stream_stopped_or_incomplete');self.assertIsNone(red)

    def test_transport_loss_no_future_boundary(self):
        clock=Clock()
        class Broken(OpenFakeSocket):
            def recv(self,timeout):
                if self.pending:return super().recv(timeout)
                self.clock.t+=SEC
                raise OSError('synthetic transport loss')
        sock=Broken(clock)
        r,red=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
        self.assertEqual(r['status'],'stream_stopped_or_incomplete')
        self.assertEqual(r['receipt']['reached_minute_boundaries'],0)
        self.assertFalse(red.continuity)
        self.assertEqual(sock.sent,['auth','subscribe','remove_session'])

    def test_busy_cleanup_drains_frames(self):
        clock=Clock()
        class Busy(OpenFakeSocket):
            def __init__(self,c):super().__init__(c);self.n=0
            def send(self,raw):
                super().send(raw)
                if self.sent[-1]=='remove_session':self.n=3500
            def recv(self,timeout):
                if self.n:
                    self.n-=1
                    clock.t+=timedelta(milliseconds=1)
                    return json.dumps(dict(type='ORDER_BOOK'))
                return super().recv(timeout)
        sock=Busy(clock)
        r,_=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
        self.assertTrue(r['cleanup_ack'])
        self.assertEqual(r['cleanup']['frames'],3501)

    def _full_collect(self,*,refill=False,after_used=0,cleanup_ack=True,ref_error=False):
        clock=Clock(step=0.001)
        a,b=batches(self.plan)
        calls=[]
        class R:
            def read(_,name):
                calls.append(name)
                if name=='subscription_quota':return quota()
                if name=='after_subscription':return quota(used=after_used)
                if name=='permissions':return perms()
                if name in ('history_quota','after_history'):return quota(True)
                if name.startswith('snapshot'):return snap(a if name=='snapshot_0' else b,clock.t,240 if refill and name=='snapshot_0' else None)
                if ref_error:raise RuntimeError('synthetic')
                sym=name.split('_')[-1];rows=[]
                start=clock.t.replace(second=0,microsecond=0)-6*M
                for i in range(7):
                    t=start+i*M
                    rows.append(dict(code=code(sym),time_key=ms(t),date=int(t.astimezone(NY).strftime('%Y%m%d')),
                                     open_price=10,high_price=11,low_price=9,close_price=10.25,volume=100))
                return dict(ret_code=0,data=dict(kline_list=rows))
        def observer(*args,**kw):
            sock=OpenFakeSocket(clock)
            r,red=observe(*args,open_socket=lambda:sock,**kw)
            r['cleanup_ack']=cleanup_ack
            return r,red
        out=collect(R(),APPKEY,KEY,self.plan,self.meta,clock=clock,monotonic=clock.mono,
                    sleep=lambda seconds:setattr(clock,'t',clock.t+timedelta(seconds=seconds)),observer=observer)
        return out,calls

    def test_14_or_15_rest_requests_and_later_receipts(self):
        for refill,n in ((False,14),(True,15)):
            out,calls=self._full_collect(refill=refill)
            self.assertEqual(out['status'],'completed_recovery_diagnostic_only',out)
            self.assertEqual(len(calls),n);self.assertEqual(out['rest_successful'],n)
            self.assertEqual(calls[0],'subscription_quota');self.assertEqual(out['subscription_proposal']['allocated'],34)
            self.assertTrue(out['quota_release_verified'])
            self.assertTrue(out['cleanup_gate']['cleanup_confirmed'])
            self.assertEqual(out['benchmark_stability']['reference_requests_observed'],8)
            self.assertNotIn('payload',json.dumps(out))
            self.assertFalse(out['admitted_for_execution'])

    def test_no_refs_on_cleanup_failure_even_if_quota_equal(self):
        for after,ack in ((34,True),(0,False)):
            out,calls=self._full_collect(after_used=after,cleanup_ack=ack)
            self.assertEqual(out['status'],'quota_reconciliation_required')
            self.assertFalse(any(n.startswith('kline_') for n in calls))
            self.assertFalse(out['cleanup_gate']['cleanup_confirmed'])

    def test_reference_error_stops_no_retry_retains_stream(self):
        out,calls=self._full_collect(ref_error=True)
        self.assertEqual(out['status'],'reference_or_pilot_stopped_or_unavailable')
        self.assertEqual(sum(x.startswith('kline_') for x in calls),1)
        self.assertTrue(out['quota_release_verified'])
        self.assertEqual(out['stream']['status'],'completed_diagnostic_only')

if __name__=='__main__':unittest.main()
