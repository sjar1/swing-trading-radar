import json,unittest
from datetime import timedelta
from bot2_joint_context_runner import collect
from bot2_joint_context_pilot import _iex_batches,_batches
from bot2_ranked_data_challenger import freeze
from bot2_moomoo_readonly import code
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O
from test_bot2_moomoo_breadth_context_shadow import rc

M=timedelta(minutes=1);S=timedelta(seconds=1);D=O+30*M

class Clock:
    def __init__(self,t):self.t=t
    def __call__(self):return self.t
    def sleep(self,s):self.t+=s*S
def serial_wave(items,f):return [f(x) for x in items]
class Fake:
    def __init__(self,clock,plan,provider,fail=None,truncate=False):
        self.clock=clock;self.plan=plan;self.provider=provider;self.calls=[];self.fail=fail;self.truncate=truncate
    def read(self,name):
        self.calls.append(name)
        if self.fail==name:raise RuntimeError('RAW_SECRET_SHOULD_NEVER_LEAVE')
        at=self.clock()
        if name.startswith('quota'):
            return {'ret_code':0,'data':{'total':300,'used':0,'remaining':300}}
        if name.startswith('mm_'):
            _,k,i=name.split('_');price=10.5+int(k)*.5
            return rc(_batches(self.plan)[int(i)],at,price,age=1)['payload']
        if name.startswith('dia_first') or name.startswith('dia_later'):
            pairs=((D-16*M,10),(D-15*M,10),(D-M,11),(D,11))
            return dict(ret_code=0,data={'kline_list':[dict(code=code('DIA'),time_key=int(t.timestamp()*1000),
                date=int(O.strftime('%Y%m%d')),open_price=v,high_price=v,low_price=v,close_price=v,volume=100) for t,v in pairs]})
        if name.startswith('iex_'):
            _,k,i=name.split('_');price=10+int(k)
            return dict(quotes={n:dict(t=(at-S).isoformat(),bp=price,ap=price+.01,bs=100,**{'as':100}) for n in _iex_batches(self.plan)[int(i)]})
        if name.startswith('sip_'):
            _,k,i=name.split('_');k=int(k);t=D-(16 if k==0 else 1)*M;price=10+k
            return dict(bars={n:[dict(t=t.isoformat(),o=price,h=price,l=price,c=price,v=100)] for n in _iex_batches(self.plan)[int(i)]},next_page_token=None)
        if name.startswith('dia_trade_'):
            _,_,k,j=name.split('_');k=int(k);t=D-(16 if k==0 else 1)*M;price=10+k
            rows=[dict(t=(t+S).isoformat(),p=price,s=100,c=[' '],z='B',x='P',i=1)] if j=='0' else []
            return dict(symbol='DIA',trades=rows,next_page_token='token'+j if self.truncate else None)
        raise ValueError('unexpected')
class Coordinator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=snapshot();cls.p=freeze(cls.s,PUB,PRIOR)
    def run_collect(self,*,start=None,mm_fail=None,alp_fail=None,truncate=False):
        clock=Clock(start or D-17*M)
        m=Fake(clock,self.p,'mm',mm_fail);a=Fake(clock,self.p,'alp',alp_fail,truncate)
        r=collect(self.s,PUB,PRIOR,D,m,a,clock=clock,sleep=clock.sleep,run_wave=serial_wave)
        return r,m,a
    def test_complete_and_bounded(self):
        r,m,a=self.run_collect()
        self.assertEqual(r['status'],'completed_diagnostic_only',r)
        self.assertEqual(r['request_counts'],{'moomoo':8,'alpaca':26})
        self.assertEqual(r['context']['observations']['0']['ages']['5']['universe']['modes']['conflict_veto_union']['paired'],500)
        self.assertTrue(r['dia']['modes']['close_label']['later_stable'])
        self.assertTrue(all(v['exact_reference_reconstruction'] for v in r['dia']['attribution']['endpoints'].values()))
        self.assertFalse(r['admitted_for_execution'])
        self.assertNotIn('"payload"',json.dumps(r));self.assertNotIn('"bid_price"',json.dumps(r))
    def test_outside_start_window_no_calls(self):
        r,m,a=self.run_collect(start=D-14*M)
        self.assertEqual(r['status'],'outside_predeclared_start_window');self.assertFalse(m.calls or a.calls)
    def test_failure_stops_no_retry_and_sanitized(self):
        r,m,a=self.run_collect(mm_fail='mm_0_1')
        self.assertEqual(r['status'],'stopped_or_unavailable');self.assertEqual(m.calls,['quota_before','mm_0_0','mm_0_1'])
        self.assertEqual(a.calls,[]);self.assertNotIn('RAW_SECRET',json.dumps(r))
    def test_two_page_truncation_stays_missing(self):
        r,m,a=self.run_collect(truncate=True)
        self.assertEqual(r['status'],'completed_diagnostic_only',r)
        self.assertEqual(r['request_counts']['alpaca'],28)
        self.assertTrue(all(x['status']=='unavailable' for x in r['dia']['attribution']['endpoints'].values()))
    def test_mature_only_after_cutoff(self):
        r,m,a=self.run_collect()
        for x in r['requests']:
            if x['name'].startswith(('sip_','dia_trade_')):
                self.assertGreaterEqual(x['requested_at'],(D+20*M).isoformat())
    def test_near_boundary_opt_in(self):
        from test_bot2_joint_timing_repair import fixtures,plan
        j,p=fixtures()
        j=json.loads(json.dumps(j).replace('2026-12-31','2026-12-23'))
        p=json.loads(json.dumps(p).replace('2026-12-31','2026-12-23'))
        tp=plan(j,p,evaluation_session='2026-12-28',locked_at='2026-12-23T19:15:00+00:00')
        clock=Clock(D-17*M);m=Fake(clock,self.p,'mm');a=Fake(clock,self.p,'alp')
        r=collect(self.s,PUB,PRIOR,D,m,a,clock=clock,sleep=clock.sleep,run_wave=serial_wave,timing_plan=tp)
        self.assertEqual(r['status'],'completed_diagnostic_only',r)
        self.assertEqual(r['request_counts'],{'moomoo':8,'alpaca':26})
        self.assertEqual(r['timing_repair']['plan_digest'],tp['plan_digest'])
        for k,base in enumerate((D-15*M,D)):
            for provider,prefix in [('iex','iex'),('moomoo','mm')]:
                times=[x for x in r['requests'] if x['name'].startswith(f'{prefix}_{k}_')]
                self.assertEqual(min(x['requested_at'] for x in times),(base-tp['leads_seconds'][provider]*S).isoformat())
                self.assertTrue(all(x['received_at']<base.isoformat() for x in times))
        self.assertEqual(r['context']['observations']['0']['ages']['5']['universe']['modes']['conflict_veto_union']['paired'],500)
        self.assertFalse(r['admitted_for_execution'])
        self.assertNotIn('"payload"',json.dumps(r))
    def test_tampered_plan_stops_before_credentials(self):
        from test_bot2_joint_timing_repair import plan
        clock=Clock(D-17*M);m=Fake(clock,self.p,'mm');a=Fake(clock,self.p,'alp')
        r=collect(self.s,PUB,PRIOR,D,m,a,clock=clock,sleep=clock.sleep,run_wave=serial_wave,timing_plan=plan())
        self.assertEqual(r['status'],'stopped_or_unavailable');self.assertFalse(m.calls or a.calls)
if __name__=='__main__':unittest.main()
