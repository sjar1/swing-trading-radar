import unittest
from datetime import timedelta
from test_bot2_native_context_rolling50 import snap,bar,native,N,O,PUB,PRIOR,BENCHMARKS,S,M
from bot2_native_context_rolling50 import SOURCE
from bot2_native_target_support import archive_bound,review

D=O+30*M; SELECT=D-4*M; AUDIT=D+20*M
NAMES=N[:50]

def history():
    return [dict(bar(s,O+j*5*M,10.2 if j==4 else 10),volume_unit='shares_per_5min')
            for s in NAMES for j in range(5)]

def minute():
    return [bar(s,O+j*M,10,'iex',M) for s in NAMES for j in range(29)]

def quote():
    return [dict(source='iex',symbol=s,t=D-2*S,received_at=D-S,bp=10,ap=10.01,bs=100,**{'as':100})
            for s in NAMES]

class NativeTargetTests(unittest.TestCase):
    def audit(self,h,m,q,ctx=None):
        return review(snap(),PUB,PRIOR,D,SELECT,AUDIT,
                      native(decision=D) if ctx is None else ctx,h,m,q)
    def test_archive_bounds(self):
        q={'expected_five_minute_blocks':1196,'blocks':{'native_only':498,'agreement':696,'missing_both':2},'recent':{'full22':2}}
        r=archive_bound(q,26)
        self.assertEqual((r['full_native_prefix_lower'],r['full_native_prefix_upper']),(24,25))
        self.assertEqual(r['valid_native'],1194)
        self.assertFalse(r['live_receipts_verified'])
    def test_invalid_aggregate_rejected(self):
        with self.assertRaises(ValueError):archive_bound({'expected_five_minute_blocks':10,'blocks':{'agreement':9},'recent':{'full22':1}},2)
    def test_complete_history_and_minute_both(self):
        r=self.audit(history(),minute(),quote())
        self.assertEqual((r['original_joint'],r['native_joint'],r['added'],r['lost']),(50,50,0,0))
        self.assertFalse(r['execution_admitted'])
    def test_increment_no_invented_minute(self):
        m=[r for r in minute() if not (r['symbol']==NAMES[0] and r['label']==O+23*M)]
        r=self.audit(history(),m,quote())
        self.assertEqual((r['original_joint'],r['native_joint'],r['added']),(49,50,1))
    def test_missing_invalid_late_native_and_stale_quote(self):
        h=history();h[0]['v']=0;h[5]['received_at']=D
        h[10]['volume_unit']='shares_per_minute'
        q=quote();q[3]['t']=D-6*S
        r=self.audit(h,minute(),q)
        self.assertEqual((r['native_shape'],r['native_joint'],r['lost']),(47,46,3))
    def test_same_source_revision_disagreement_veto(self):
        h=history();h[4].update(c=10.3,h=10.3)
        r=self.audit(h,minute(),quote())
        self.assertEqual(r['native_joint'],49);self.assertEqual(r['endpoint_revision_conflicts'],1)
    def test_missing_archive_unknown(self):
        r=self.audit(None,minute(),quote())
        self.assertIsNone(r['native_joint']);self.assertIsNone(r['added'])
    def test_reject_sip_history(self):
        h=history();h[0]['source']='sip'
        with self.assertRaises(ValueError):self.audit(h,minute(),quote())
    def test_invalid_latest_native_not_replaced(self):
        h=history();h.append(dict(h[0],revision_at=D-2*S,received_at=D-S,v=0))
        self.assertEqual(self.audit(h,minute(),quote())['native_joint'],49)
    def test_missing_market_benchmark_blocks(self):
        ctx=native(N+tuple(s for s in BENCHMARKS if s!='DIA'),decision=D)
        r=self.audit(history(),minute(),quote(),ctx)
        self.assertEqual((r['native_shape'],r['native_joint']),(50,0))

if __name__=='__main__':unittest.main()
