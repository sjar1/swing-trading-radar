"""Synthetic comparisons only; no provider access or execution."""
import copy,json,unittest
from test_bot2_rolling_top50 import engine,receipts,D,M,S,N,rows
from bot2_joint_context_pilot import _iex_batches
from bot2_rolling_reference_review import review_decision,summarize_references
from bot2_rolling_top50_review import review
from test_bot2_rolling_top50_review import frozen,anchor
from test_bot2_rolling_top50 import PUB,PRIOR

def reference(e,d,sign=1,missing=()):
    a=[]
    for k,t in enumerate((d-15*M,d)):
        b={}
        for i,ss in enumerate(_iex_batches(e.p)):
            req=d+20*M+i*S;at=req+S;price=10 if k==0 else 10+sign*.5
            b[i]=dict(names=ss,requested_at=req,received_at=at,feed='sip',label=t-M,
                payload={'bars':{s:[dict(t=t-M,o=price,h=price,l=price,c=price,v=100)]
                                for s in ss if s not in missing},'next_page_token':None})
        a.append(b)
    return a

class ReviewTest(unittest.TestCase):
    def setUp(self):
        self.e=engine();self.e.record(D-15*M,*receipts(self.e.p,D-15*M))
        self.e.record(D,*receipts(self.e.p,D,10.2,overrides={N[-1]:10.8}))
        self.state=self.e.refresh(D);self.a=D+21*M
    def go(self,sip=None,records=None,a=None):
        return review_decision(self.e,D,a or self.a,sip,target_records=records)
    def test_reference_only_never_changes_selection(self):
        yes=self.go(reference(self.e,D));no=self.go(reference(self.e,D,-1))
        self.assertEqual(yes['selected_sha256'],no['selected_sha256'])
        self.assertEqual(self.e.current(D),self.state)
        self.assertEqual(yes['groups']['rolling50']['direction_partition']['agree'],50)
        self.assertEqual(no['groups']['rolling50']['direction_partition']['disagree'],50)
        self.assertEqual(yes['groups']['rolling50']['risk']['65']['ref_pass_proxy_pass'],50)
        self.assertEqual(no['groups']['rolling50']['risk']['65']['ref_fail_proxy_pass'],50)
        self.assertNotIn(N[-1],json.dumps(yes))
    def test_missing_reference_not_confirmation(self):
        for sip in (None,[{},{}]):
            r=self.go(sip)
            self.assertEqual(r['reference_pairs'],0)
            self.assertEqual(r['groups']['rolling50']['risk']['65']['ref_unknown_proxy_pass'],50)
            self.assertEqual(r['groups']['original26']['direction_partition']['reference_missing'],26)
    def test_exact_joint_same_target_risk(self):
        r=self.go(reference(self.e,D,-1),rows(N[-1],range(24)))
        g=r['joint']['iex/open']
        self.assertEqual(g['rolling50']['qualified'],1)
        self.assertEqual(g['rolling50']['risk']['50']['ref_fail_proxy_pass'],1)
        self.assertEqual(g['fixed50']['qualified'],0)
        self.assertEqual(g['promoted']['qualified'],1)
        self.assertEqual(g['original26']['qualified'],0)
    def test_later_ohlcv_receipt_not_ready(self):
        rr=rows(N[-1],range(24));rr[15]['received_at']=D+S
        r=self.go(reference(self.e,D),rr)
        self.assertEqual(r['joint']['iex/open']['rolling50']['qualified'],0)
    def test_missing_target_vs_empty_receipts(self):
        self.assertIsNone(self.go()['joint'])
        self.assertEqual(self.go(records=[])['joint']['iex/open']['rolling50']['qualified'],0)
    def test_bad_reference_or_time_rejected(self):
        rr=reference(self.e,D)
        with self.assertRaises(ValueError):self.go(rr,a=D+19*M)
        rr[0][0]['payload']['next_page_token']='truncated'
        with self.assertRaises(ValueError):self.go(rr)
        with self.assertRaises(ValueError):review_decision(self.e,D+5*M,self.a)
    def test_not_yet_mature(self):
        r=self.go(a=D+M)
        self.assertEqual(r['reference_status'],'not_yet_mature')
        self.assertEqual(r['reference_pairs'],0)
        self.assertFalse(r['execution_admitted'])
    def test_own_exclusion_and_no_cohort_denominator(self):
        e=engine();e.record(D-15*M,*receipts(e.p,D-15*M))
        e.record(D,*receipts(e.p,D,10.2,miss_ix=N[375:],miss_mm=N[375:]))
        e.refresh(D)
        r=review_decision(e,D,self.a,reference(e,D),target_records=rows(N[0],range(24)))
        self.assertEqual(r['groups']['rolling50']['qualified'],0)
        self.assertEqual(r['joint']['iex/open']['rolling50']['qualified'],0)
    def test_session_audit_does_not_modify_base_result(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2,overrides={N[-1]:10.8})}
        h={D:rows(N[-1],range(24))}
        base=review(frozen(),PUB,PRIOR,D+5*M,a,h)
        r=review(frozen(),PUB,PRIOR,D+5*M,a,h,
            mature_references={D:reference(self.e,D,-1)},reference_audit_at=D+21*M)
        extra=r.pop('mature_reference_audit')
        self.assertEqual(base,r)
        self.assertEqual(extra['reference_status_counts'],{'supplied_mature':1,'not_yet_mature':1})
        self.assertEqual(extra['expected_reference_pairs'],1000)
        self.assertEqual(extra['groups']['rolling50']['false_pass_boundaries']['65'],1)
        self.assertEqual(extra['joint']['iex/open']['rolling50']['qualified_slots'],1)
        self.assertEqual(extra['joint']['iex/open']['rolling50']['false_pass_boundaries']['65'],1)
        self.assertIsNone(extra['independent_session_count'])

    def test_session_future_reference_and_duplicates_rejected(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2)}
        with self.assertRaises(ValueError):
            review(frozen(),PUB,PRIOR,D,a,mature_references={D+5*M:[{},{}]},reference_audit_at=self.a)
        with self.assertRaises(ValueError):
            review(frozen(),PUB,PRIOR,D,a,mature_references={})
        x=self.go(reference(self.e,D))
        with self.assertRaises(ValueError):summarize_references([x,x],self.a)
if __name__=='__main__':unittest.main()
