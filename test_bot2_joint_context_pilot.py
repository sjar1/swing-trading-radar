import copy,unittest
from datetime import timedelta
from bot2_joint_context_pilot import plan,review,_iex_batches
from bot2_moomoo_breadth_context_shadow import _batches
from bot2_ranked_data_challenger import freeze
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
from test_bot2_moomoo_breadth_context_shadow import rc
from bot2_moomoo_readonly import BENCHMARKS

M=timedelta(minutes=1);S=timedelta(seconds=1);D=O+30*M;A=D+21*M

class JointContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap=snapshot();cls.p=freeze(cls.snap,PUB,PRIOR);cls.mm=_batches(cls.p);cls.ix=_iex_batches(cls.p)
    def receipts(self,kind,sign=1,missing=(),stale=(),overlap=()):
        out=[]
        for k,t in enumerate((D-15*M,D)):
            batches=self.mm if kind=='mm' else self.ix;rows={}
            for i,n in enumerate(batches):
                if kind=='mm':
                    # Explicit serial request/response pair, two anchors.
                    at=t-(3-2*i)*S; r=rc(n,at,10.5 if k==0 else 10.5+sign*.5,age=1)
                    r['payload']['data']['quote_list']=[v for v,s in zip(r['payload']['data']['quote_list'],n) if s not in missing]
                elif kind=='iex':
                    at=t-((4 if i<3 else 2) if i<5 else 1)*S
                    # first wave 3, second 2, final priority request after wave2
                    req=at-S
                    price=10 if k==0 else 10+sign*.5
                    r=dict(names=n,requested_at=req.isoformat(),received_at=at.isoformat(),feed='iex',
                       payload={'quotes':{s:dict(t=(at-(7 if s in stale else 0.25)*S).isoformat(),bp=price,
                       ap=price+(.5 if s in overlap else .01),bs=100,**{'as':100})
                       for s in n if s not in missing}})
                else:
                    req=D+20*M+i*S;at=req+S
                    price=10 if k==0 else 10+sign*.5
                    r=dict(names=n,requested_at=req.isoformat(),received_at=at.isoformat(),feed='sip',
                        label=(t-M).isoformat(),payload={'bars':{s:[dict(t=(t-M).isoformat(),o=price,h=price,l=price,c=price,v=100)]
                        for s in n if s not in missing},'next_page_token':None})
                rows[i]=r
            out.append(rows)
        return out
    def run_review(self,mm=None,ix=None,sip=None):
        return review(self.snap,PUB,PRIOR,D,A,self.receipts('mm') if mm is None else mm,
          self.receipts('iex') if ix is None else ix,self.receipts('sip') if sip is None else sip)
    def group(self,r,group='universe',lag=0,age=5):
        return r['observations'][str(lag)]['ages'][str(age)][group]
    def test_plan_bounded(self):
        a=plan(self.snap,PUB,PRIOR,D)
        self.assertEqual(len(a['moomoo_posts']),4);self.assertEqual(len(a['iex_quotes']),12)
        self.assertEqual(len(a['sip_minutes']),12);self.assertEqual(a['maximum_alpaca_gets'],28)
        self.assertEqual([v['symbols'] for v in a['iex_quotes'][:6]],[100,100,100,100,74,30])
        self.assertTrue(all(v['method']=='GET' for v in a['iex_quotes']+a['sip_minutes']))
    def test_actual_increment_and_reference(self):
        a=self.group(self.run_review(ix=self.receipts('iex',missing=N[:150])))
        self.assertEqual(a['modes']['iex_quote_envelope']['paired'],350)
        self.assertEqual(a['additions'],150);self.assertEqual(a['net_pairs'],150)
        self.assertEqual(a['modes']['conflict_veto_union']['paired'],500)
        self.assertEqual(a['modes']['iex_quote_envelope']['target_coverage_pass'],0)
        self.assertEqual(a['modes']['conflict_veto_union']['target_coverage_pass'],500)
        self.assertEqual(a['added_reference'],{'agree':150})
    def test_conflicts_never_create_direction(self):
        a=self.group(self.run_review(mm=self.receipts('mm',sign=-1)))
        self.assertEqual(a['conflict_losses'],500);self.assertEqual(a['net_pairs'],-500)
        self.assertEqual(a['modes']['conflict_veto_union']['paired'],0)
    def test_cross_source_endpoints_not_combined(self):
        mm=self.receipts('mm');ix=self.receipts('iex')
        mm[1]={};ix[0]={}
        self.assertEqual(self.group(self.run_review(mm,ix))['modes']['conflict_veto_union']['paired'],0)
    def test_stale_and_wide(self):
        a=self.group(self.run_review(ix=self.receipts('iex',stale=N[:10],overlap=N[10:20])))
        self.assertEqual(a['iex_first_fresh'],490)
        self.assertEqual(a['modes']['iex_quote_envelope']['paired'],480)
        self.assertEqual(a['additions'],20)
    def test_mature_unknown_and_false_reference(self):
        a=self.group(self.run_review(ix=self.receipts('iex',missing=N),sip=self.receipts('sip',sign=-1)))
        self.assertEqual(a['added_reference'],{'disagree':500})
        self.assertEqual(a['modes']['conflict_veto_union']['reference_risk']['65']['ref_fail_proxy_pass'],500)
        a=self.group(self.run_review(ix=self.receipts('iex',missing=N),sip=[{},{}]))
        self.assertEqual(a['added_reference'],{'reference_unknown':500})
        self.assertEqual(a['modes']['conflict_veto_union']['reference_risk']['65']['ref_unknown_proxy_pass'],500)
    def test_keep_full_peer_denominator(self):
        a=self.group(self.run_review(ix=[{},{}],mm=self.receipts('mm',missing=N[250:])),group='prior250')
        self.assertEqual(a['modes']['conflict_veto_union']['paired'],250)
        self.assertEqual(a['modes']['conflict_veto_union']['target_coverage_pass'],0)
    def test_page_and_immature_ref_rejected(self):
        for field,val in (('next_page_token','truncated'),):
            r=self.receipts('sip');r[1][0]['payload'][field]=val
            with self.assertRaises(ValueError):self.run_review(sip=r)
        r=self.receipts('sip');r[0][0]['requested_at']=(D+19*M).isoformat()
        with self.assertRaises(ValueError):self.run_review(sip=r)
    def test_out_of_scope_and_parallel_rejected(self):
        r=self.receipts('iex');r[0][0]['payload']['quotes']['OTHER']={}
        with self.assertRaises(ValueError):self.run_review(ix=r)
        r=self.receipts('iex')
        for i in (3,4):r[0][i]['requested_at']=r[0][0]['requested_at']
        with self.assertRaises(ValueError):self.run_review(ix=r)
    def test_late_receipt_never_backdates(self):
        r=self.receipts('iex');r[1][5]['received_at']=(D+S).isoformat()
        a=self.run_review(ix=r)
        self.assertEqual(self.group(a,'quality_cohort',0)['iex_last_fresh'],0)
        self.assertEqual(self.group(a,'quality_cohort',2)['iex_last_fresh'],26)
    def test_no_live_admission(self):
        r=self.run_review();self.assertFalse(r['admitted_for_execution'])
        self.assertFalse(r['minute_bar_recovery_claimed']);self.assertEqual(r['network_calls'],0)
if __name__=='__main__':unittest.main()
