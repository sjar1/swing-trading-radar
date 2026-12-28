from datetime import datetime,timedelta
import base64
import json
import unittest
from unittest.mock import Mock
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from test_bot2_ranked_data_challenger import snapshot,N
from bot2_moomoo_stream_pilot import DAY,PRIOR,WS_URL,auth_frame,verified_frozen,StreamREST,collect,observe
from bot2_ranked_data_challenger import freeze,batches,select_snapshot_pool,stream_plan
from bot2_moomoo_readonly import code,BENCHMARKS
from hashlib import sha256

O=datetime.fromisoformat('2026-12-29T09:30:00-05:00')
C=O+timedelta(minutes=390)
P=O-timedelta(hours=3)
A=O+timedelta(minutes=10)
SEC=timedelta(seconds=1)
KEY=Ed25519PrivateKey.generate()
APPKEY='a'*32

def fixture():
    s=snapshot();s['prior']=[x+'T09:30:00-05:00' for x in PRIOR]
    s['frozen_at']=(P-SEC).isoformat();s['window'].update(date=DAY.isoformat(),open=O.isoformat(),close=C.isoformat(),entry_end=(O+timedelta(minutes=345)).isoformat())
    raw=json.dumps(s).encode()
    meta=dict(session=DAY.isoformat(),session_sha256=sha256(raw).hexdigest(),archive_sha256='b'*64,artifact_id=123,run_id=456,published_at=P.isoformat())
    return raw,meta

def perms():return dict(ret_code=0,data=dict(open_api_granted=True,quotas=dict(sub_limit=300,history_kline_limit=300),us_lv2_books=dict(nasdaq_totalview=True,arca=True),markets=[dict(market='US',items=[dict(key='us_stock',category='stock',level='LV3')])]))
def quota(history=False,used=0):
    d=dict(total=300,used=used,remaining=300-used)
    if history:d.update(pool='standard',reserved=0,available=300-used)
    return dict(ret_code=0,data=d)
def snap(names,t,maximum=None):
    stocks=[s for s in names if s not in BENCHMARKS]
    names=tuple(stocks if maximum is None else stocks[:maximum])+tuple(s for s in names if s in BENCHMARKS)
    return dict(ret_code=0,data=dict(snapshot_list=[dict(code=code(s),update_time=int(t.timestamp()*1000),data_date=DAY.isoformat(),last_price=10,bid_price=9.99,ask_price=10.01,bid_vol=100,ask_vol=100,sec_status='NORMAL',suspension=False) for s in names]))


class Clock:
    def __init__(self,step=0):self.t=A;self.step=step
    def __call__(self):
        self.t+=timedelta(seconds=self.step);return self.t
    def mono(self):return (self.t-A).total_seconds()


class FakeSocket:
    def __init__(self,clock,skip=False,auth_error=False):
        self.clock=clock;self.sent=[];self.pending=[];self.closed=False;self.skip=skip;self.auth_error=auth_error
    def send(self,raw):
        frame=json.loads(raw);self.sent.append(frame['action'])
        if frame['action']=='auth':
            self.pending.append(dict(ret_code=-9) if self.auth_error else dict(id='bot2-auth',session_id='synthetic',server_time=1))
        else:
            self.pending.append(dict(ret_code=0,data=dict(id=frame['id'],code=0),skipped=[dict(code='US.DIA')] if self.skip and frame['action']=='subscribe' else []))
    def recv(self,timeout):
        if self.pending:
            self.clock.t+=SEC
            return json.dumps(self.pending.pop(0))
        self.clock.t+=timedelta(seconds=timeout);raise TimeoutError
    def close(self):self.closed=True


class StreamPilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw,cls.meta=fixture();cls.plan=verified_frozen(cls.raw,cls.meta)
        one,_=batches(cls.plan)
        selected=select_snapshot_pool(cls.plan,[dict(requested=one,received_at=A.isoformat(),payload=snap(one,A))],A+SEC)
        cls.proposal=stream_plan(cls.plan,selected,300)

    def test_exact_next_session_and_signed_ws_auth(self):
        p=auth_frame(APPKEY,KEY,123,'a'*32)
        d=p['data'];KEY.public_key().verify(base64.b64decode(d['authorization']),b'123\n'+b'a'*32+b'\nWEBSOCKET\nws/auth')
        self.assertEqual(p['action'],'auth');self.assertEqual(WS_URL,'wss://webapi-quote.moomoo.com/ws')
        for change in (dict(session='2026-12-28'),dict(session_sha256='wrong'),dict(published_at=O.isoformat())):
            with self.assertRaises(ValueError):verified_frozen(self.raw,{**self.meta,**change})

    def test_rest_bound_and_no_trade_paths(self):
        r=StreamREST(APPKEY,KEY,self.plan,provider_quote_only_verified=True)
        self.assertEqual(len(r._requests),7)
        self.assertTrue(all(x.path.startswith('/api/v1.0/quote/') for x in r._requests.values()))
        self.assertEqual(r._minimum_interval_seconds,1.25)
        with self.assertRaises(Exception):r.read('orders')

    def test_bounded_stream_cleanup_even_without_data(self):
        clock=Clock();sock=FakeSocket(clock)
        r=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
        self.assertEqual(sock.sent,['auth','subscribe','remove_session'])
        self.assertTrue(sock.closed);self.assertTrue(r['cleanup_ack']);self.assertTrue(r['subscription_confirmed'])
        self.assertEqual(r['receipt']['labels']['open_label']['expected'],150)
        self.assertEqual(r['receipt']['labels']['open_label']['post_hypothetical_close_updates'],0)
        self.assertEqual(len(r['minute_boundary_receipts']),5)

    def test_partial_or_failed_auth_no_retry_cleanup(self):
        for skip,auth_error,sent in ((True,False,['auth','subscribe','remove_session']),(False,True,['auth'])):
            clock=Clock();sock=FakeSocket(clock,skip,auth_error)
            r=observe(APPKEY,KEY,self.proposal,O,C,open_socket=lambda:sock,clock=clock,monotonic=clock.mono)
            self.assertEqual(sock.sent,sent);self.assertTrue(sock.closed)
            self.assertFalse(r['subscription_confirmed']);self.assertEqual(r['status'],'stream_stopped_or_incomplete')

    def test_rest_six_or_seven_calls_quota_release_and_no_raw(self):
        for refill,expected in ((False,6),(True,7)):
            clock=Clock(step=0.01);a,b=batches(self.plan)
            class R:
                def read(_,name):
                    if name=='permissions':return perms()
                    if name in ('history_quota','after_history'):return quota(True)
                    if name in ('subscription_quota','after_subscription'):return quota()
                    return snap(a if name=='snapshot_0' else b,clock.t,230 if refill and name=='snapshot_0' else None)
            ob=Mock(return_value=dict(status='completed_diagnostic_only',cleanup_ack=True))
            r=collect(R(),APPKEY,KEY,self.plan,self.meta,clock=clock,observer=ob)
            self.assertTrue(r['quota_release_verified']);self.assertEqual(r['rest_attempted'],expected)
            self.assertEqual(r['selection']['target'],250);self.assertNotIn('selected',r['selection'])
            self.assertNotIn('kline',r['subscription_proposal']);self.assertTrue(ob.called)
            self.assertEqual(r['subscription_proposal']['allocated'],60)
            self.assertEqual(r['orders_submitted'],0);self.assertFalse(r['admitted_for_execution'])

    def test_quota_guard_and_release_mismatch(self):
        clock=Clock(step=0.01);a,_=batches(self.plan)
        class R:
            def __init__(self,low=False):self.low=low
            def read(self,name):
                if name=='permissions':return perms()
                if name in ('history_quota','after_history'):return quota(True)
                if name=='subscription_quota':return quota(used=250 if self.low else 0)
                if name=='after_subscription':return quota(used=60)
                return snap(a,clock.t)
        ob=Mock(return_value=dict(status='completed_diagnostic_only'))
        r=collect(R(True),APPKEY,KEY,self.plan,self.meta,clock=clock,observer=ob)
        self.assertEqual(r['status'],'quota_or_headroom_unverified');self.assertFalse(ob.called)
        r=collect(R(),APPKEY,KEY,self.plan,self.meta,clock=clock,observer=ob)
        self.assertEqual(r['status'],'quota_reconciliation_required');self.assertFalse(r['quota_release_verified'])

if __name__=='__main__':unittest.main()
