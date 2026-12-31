from datetime import timedelta
import unittest
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
from bot2_native_context_rolling50 import review,SOURCE,BENCHMARKS

M=timedelta(minutes=1); S=timedelta(seconds=1); D=O+25*M; A=D+25*M

def snap():
    s=snapshot();s['window']['entry_start']=(O+15*M).isoformat()
    return s

def bar(s,label,price,source=SOURCE,step=5*M,receipt=None):
    end=label+step
    return dict(source=source,symbol=s,label=label,revision_at=end,
                received_at=receipt or end+S,o=price,h=price,l=price,c=price,
                v=100,volume_unit='shares_per_minute')

def native(names=N+BENCHMARKS,decision=D):
    return [bar(s,t,p) for s in names for t,p in
            ((decision-25*M,10),(decision-10*M,10.1 if s in BENCHMARKS else 10.2))]

def minutes(names=N[:50]):
    return [bar(s,O+i*M,10,'iex',M) for s in names for i in range(24)]

def quotes(names=N[:50]):
    return [dict(source='iex',symbol=s,t=D-2*S,received_at=D-S,bp=10,ap=10.01,bs=100,**{'as':100}) for s in names]

class NativeContextTests(unittest.TestCase):
    def run_review(self,records,**kwargs):
        return review(snap(),PUB,PRIOR,D,A,records,**kwargs)
    def test_full_denominator_and_target_joint(self):
        r=self.run_review(native(),minute_receipts=minutes(),quotes=quotes())
        self.assertEqual(r['observed_direction'],500)
        self.assertEqual(r['other_peer_denominator'],499)
        self.assertEqual(r['selected_count'],50)
        g=r['groups']['rolling50']
        self.assertEqual(g['joint_input_count'],50)
        self.assertEqual(g['thresholds']['65']['joint_context_pass'],50)
        self.assertFalse(r['execution_admitted'])
    def test_absent_target_data_not_profit_or_joint(self):
        r=self.run_review(native())
        self.assertIsNone(r['groups']['rolling50']['joint_input_count'])
        self.assertIsNone(r['reference_agreement'])
    def test_375_other_peers_not_shrunken(self):
        for n,count in ((375,0),(376,50)):
            r=self.run_review(native(N[:n]+BENCHMARKS))
            self.assertEqual(r['groups']['rolling50']['peer_coverage'],count)
    def test_late_receipt_at_decision_excluded(self):
        rows=native();rows[1]['received_at']=D
        r=self.run_review(rows)
        self.assertEqual(r['endpoint_status']['late'],1)
        self.assertEqual(r['observed_direction'],499)
    def test_revision_conflict_no_fallback(self):
        rows=native();rows.append(dict(rows[1],c=11,h=11))
        r=self.run_review(rows)
        self.assertEqual(r['endpoint_status']['conflicting_revision'],1)
        self.assertEqual(r['observed_direction'],499)
    def test_invalid_latest_not_replaced_by_old(self):
        rows=native();rows.append(dict(rows[1],revision_at=D-2*S,received_at=D-S,c=-1))
        self.assertEqual(self.run_review(rows)['endpoint_status']['invalid_price'],1)
    def test_no_stale_refill_and_missing_benchmark(self):
        r=self.run_review(native(N[:20]+('SPY','QQQ','IWM')),minute_receipts=minutes(),quotes=quotes())
        self.assertEqual(r['selected_count'],20);self.assertEqual(r['shortfall'],30)
        self.assertFalse(r['benchmark_context']['DIA'])
        self.assertEqual(r['groups']['rolling50']['joint_input_count'],0)
    def test_rolling_rotation_without_future(self):
        rows=native();rows[2*499+1].update(c=12,h=12)
        r=self.run_review(rows)
        self.assertEqual(r['overlap_prior50'],49)
        d=D+5*M
        r2=review(snap(),PUB,PRIOR,d,A,native(decision=d))
        self.assertEqual(r2['overlap_prior50'],50)
        self.assertNotEqual(r['selected_sha256'],r2['selected_sha256'])
    def test_reference_separate_from_ranking(self):
        ref=[bar(s,t,p,'sip',M,receipt=D+16*M) for s in N for t,p in
             ((D-21*M,10),(D-6*M,9))]
        r=self.run_review(native(),mature_reference=ref)
        self.assertEqual(r['reference_agreement'],{'disagree':500})
        self.assertEqual(r['groups']['rolling50']['thresholds']['65']['ref_fail_proxy_pass'],50)
        self.assertEqual(r['selected_sha256'],self.run_review(native())['selected_sha256'])
    def test_reject_delayed_source_and_offgrid(self):
        rows=native();rows[0]['source']='sip'
        with self.assertRaises(ValueError):self.run_review(rows)
        rows=native();rows[0]['label']+=M
        with self.assertRaises(ValueError):self.run_review(rows)
    def test_stale_quotes_and_missing_minute_joint_fail(self):
        q=quotes();q[0]['t']=D-10*S
        r=self.run_review(native(),minute_receipts=minutes(N[1:50]),quotes=q)
        self.assertEqual(r['groups']['rolling50']['joint_input_count'],49)

if __name__=='__main__':unittest.main()
