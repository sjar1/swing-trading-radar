import unittest
from datetime import timedelta
from bot2_moomoo_breadth_context_shadow import proposal,review,_batches,M
from bot2_ranked_data_challenger import freeze
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
from test_bot2_moomoo_regular_quote_pool import item,payload
from bot2_moomoo_readonly import BENCHMARKS

D=O+30*M
A=D+21*M
def rc(names,at,price=10.5,age=1,limit=None):
    return dict(names=names,requested_at=(at-timedelta(seconds=1)).isoformat(),
        received_at=at.isoformat(),payload=payload([item(s,at-timedelta(seconds=age),last_price=price) for s in names[:limit]]))
class BroadContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap=snapshot();cls.p=freeze(cls.snap,PUB,PRIOR);cls.a,cls.b=_batches(cls.p)
    def receipts(self,cut,price=10.5,age=1,limit=None):
        return [rc(self.a,cut-timedelta(seconds=3),price,age,limit),rc(self.b,cut-timedelta(seconds=1),price,age)]
    def ref(self,sign=1):
        return dict(feed='sip',first_label=(D-16*M).isoformat(),last_label=(D-M).isoformat(),
            requested_at=(D+20*M).isoformat(),received_at=(D+20*M+timedelta(seconds=1)).isoformat(),
            directions={s:sign for s in N+BENCHMARKS})
    def run_review(self,first=None,last=None,ref=None):
        return review(self.snap,PUB,PRIOR,D,0,self.receipts(D-15*M) if first is None else first,
            self.receipts(D,10.6) if last is None else last,A,ref)
    def test_plan_scope(self):
        p=proposal(self.snap,PUB,PRIOR);self.assertEqual([len(x['body']['code_list']) for x in p['requests']],[400,104]);self.assertEqual(p['maximum_quote_posts'],4)
        self.assertEqual(p['peer_denominator'],500)
    def test_full_pass_but_not_execution(self):
        x=self.run_review(ref=self.ref());q=x['thresholds']['5']['groups']
        self.assertEqual(q['universe']['paired'],500);self.assertEqual(q['universe']['target_coverage_pass'],500)
        self.assertEqual(q['quality_cohort']['expected_peers'],499)
        self.assertEqual(q['universe']['bounds_reference_matrix']['65']['ref_pass_proxy_pass'],500)
        self.assertEqual(x['execution_quote_count'],0);self.assertFalse(x['admitted_for_execution'])
    def test_false_pass_and_missing_ref(self):
        q=self.run_review(ref=self.ref(-1))['thresholds']['5']['groups']['universe']
        self.assertEqual(q['bounds_reference_matrix']['50']['ref_fail_proxy_pass'],500)
        q=self.run_review()['thresholds']['5']['groups']['universe']
        self.assertEqual(q['bounds_reference_matrix']['50']['ref_unknown_proxy_pass'],500)
    def test_unrequested_reserve_and_age_at_common_cutoff(self):
        cut=D-15*M;first=[rc(self.a,cut-timedelta(seconds=3),age=3)] # all 6 sec old
        q=self.run_review(first=first)['thresholds']
        self.assertEqual(q['5']['groups']['universe']['paired'],0)
        self.assertEqual(q['15']['groups']['universe']['paired'],396)
        self.assertEqual(q['5']['full_market_shortfall'],376)
    def test_only_250_does_not_shrink_gate(self):
        first=[rc(self.a,D-15*M-timedelta(seconds=2),limit=250)]
        q=self.run_review(first=first)['thresholds']['5']['groups']
        self.assertEqual(q['universe']['paired'],250);self.assertEqual(q['prior250']['target_coverage_pass'],0)
    def test_reject_foreign_late_or_immature(self):
        bad=rc(self.a,D)
        with self.assertRaises(ValueError):self.run_review(last=[bad])
        bad=rc(self.a[::-1],D-timedelta(seconds=2))
        with self.assertRaises(ValueError):self.run_review(last=[bad])
        r=self.ref();r['requested_at']=(D+15*M).isoformat()
        with self.assertRaises(ValueError):self.run_review(ref=r)
    def test_missing_anchor_all_unknown(self):
        x=self.run_review(first=[],last=[])['thresholds']['5']['groups']
        self.assertEqual(x['universe']['paired'],0);self.assertEqual(x['quality_cohort']['target_coverage_pass'],0)
if __name__=='__main__':unittest.main()
