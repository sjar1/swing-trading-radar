"""Synthetic one-time pilot tests. No network."""
from datetime import datetime,timedelta
from pathlib import Path
import hashlib,json,unittest,zipfile,tempfile
from unittest.mock import patch
from test_bot2_ranked_data_challenger import N
from bot2_native_target_jan04 import *
from bot2_native_context_receipts import proposal as cp

O=datetime.fromisoformat(DAY+'T09:30:00-05:00')
PUB=(O-3*60*M).isoformat()
def sample():
    return dict(feed='iex',provider='alpaca',frozen_at=(O-4*60*M).isoformat(),
        prior=[x+'T09:30:00-05:00' for x in PRIOR],
        window=dict(date=DAY,open=O.isoformat(),close=(O+390*M).isoformat(),
            entry_start=(O+15*M).isoformat(),entry_end=(O+345*M).isoformat()),
        volumes={s:[[100]*78 for _ in range(14)] for s in N})

class Fake:
    def __init__(self):self.t=START-2*M;self.calls=[]
    def now(self):self.t+=.002*S;return self.t
    def sleep(self,sec):self.t+=sec*S
    def get(self,slot,endpoint,p):
        self.calls.append((slot,endpoint,p));self.t+=.1*S
        names=p['symbols'].split(',')
        if endpoint.endswith('latest'):
            return {'quotes':{s:dict(t=(self.t-.1*S).isoformat(),bp=10,ap=10.001,bs=100,**{'as':100}) for s in names}}
        a,b=map(datetime.fromisoformat,(p['start'],p['end']))
        step=5*M if p['timeframe']=='5Min' else M
        labels=[];t=a
        while t<=b:labels.append(t);t+=step
        def row(s,t):
            # Exact same closing-price path across completed native and
            # minute labels, and mature SIP reference. No real market data.
            price=10+((t+step-O)/M)*(.0001 if s in BENCHMARKS else .002)
            return dict(t=t.isoformat(),o=price,h=price,l=price,c=price,v=130)
        return dict(bars={s:[row(s,t) for t in labels] for s in names},next_page_token=None)

class Pilot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=sample()
    def run_fake(self,f,reader=None,verified=True):
        return collect(self.s,PUB,reader or f.get,now=f.now,sleep=f.sleep,
            wave=lambda items,fn:[fn(i) for i in items],prior_native_verified=verified)
    def test_full_success_exact_28(self):
        f=Fake();r=self.run_fake(f)
        self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['request_count'],28);self.assertEqual(len(r['entries']),2)
        self.assertEqual(len(set(x[0] for x in f.calls)),28)
        for x in r['entries']:
            self.assertEqual(x['support']['native_joint'],50)
            self.assertEqual(x['age_matched_minute']['same_age_minute_joint'],50)
            self.assertEqual(x['reference']['reference_agreement'],{'agree':500})
            self.assertTrue(x['technical']['matched_spy_minute_volatility_observed'])
        self.assertNotIn(N[0],json.dumps(r));self.assertFalse(r['admitted_for_execution'])
    def test_zero_missing_and_gains(self):
        f=Fake()
        def get(slot,endpoint,p):
            data=f.get(slot,endpoint,p)
            if 'minute_control' in slot:data['bars']={}
            return data
        r=self.run_fake(f,get)
        self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['entries'][0]['support']['native_joint'],50)
        self.assertEqual(r['entries'][0]['support']['original_joint'],0)
        self.assertEqual(r['entries'][0]['age_matched_minute']['added'],50)
    def test_stop_on_transport_failure(self):
        f=Fake()
        def bad(*args):raise RuntimeError('transport')
        r=self.run_fake(f,bad);self.assertEqual(r['request_count'],1)
        self.assertEqual(r['status'],'stopped_or_unavailable')
    def test_late_window_zero_calls(self):
        f=Fake();f.t=START
        r=self.run_fake(f);self.assertEqual(r['status'],'missed_launch_window')
        self.assertEqual(len(f.calls),0)
    def test_no_selection_without_spy(self):
        f=Fake()
        def get(slot,endpoint,p):
            payload=f.get(slot,endpoint,p)
            if 'context' in slot:payload['bars'].pop('SPY',None)
            return payload
        r=self.run_fake(f,get)
        self.assertEqual(r['status'],'completed_diagnostic_only')
        self.assertEqual(r['request_count'],18)
        self.assertEqual(r['entries'][0]['support']['selected_count'],0)
    def test_frozen_exact_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'s.zip'
            with zipfile.ZipFile(f,'w',compression=zipfile.ZIP_DEFLATED) as z:z.writestr('session.json',json.dumps(self.s))
            m=dict(name=NAME,id=1,expired=False,digest='sha256:'+hashlib.sha256(f.read_bytes()).hexdigest(),
                   size_in_bytes=f.stat().st_size,created_at=PUB)
            self.assertEqual(frozen(f,m)[0],self.s)
            with self.assertRaises(ValueError):frozen(f,dict(m,digest='sha256:'+'0'*64))
    def test_transport_scope_no_network(self):
        t=Transport(self.s,PUB,'fake','fake',verified=True)
        self.assertRaises(ValueError,t.read,'x','/v2/orders',{})
        b=dict(endpoint='/v2/orders',params={'symbols':N[0],'feed':'iex'})
        t.register('x',b,START,END)
        with patch('bot2_native_target_jan04.clock',return_value=START):
            self.assertRaises(ValueError,t.read,'x',b['endpoint'],b['params'])
        self.assertEqual(len(t.used),0)
    def test_transport_reject_mismatched_plan_and_late(self):
        t=Transport(self.s,PUB,'fake','fake',verified=True)
        b=cp(self.s,PUB,PRIOR,DECISIONS[0])['batches'][0]
        t.register('x',b,START,DECISIONS[0])
        with patch('bot2_native_target_jan04.clock',return_value=START):
            self.assertRaises(ValueError,t.read,'x',b['endpoint'],dict(b['params'],feed='sip'))
        with patch('bot2_native_target_jan04.clock',return_value=DECISIONS[0]):
            self.assertRaises(ValueError,t.read,'x',b['endpoint'],b['params'])
        self.assertEqual(len(t.used),0)

if __name__=='__main__':unittest.main()
