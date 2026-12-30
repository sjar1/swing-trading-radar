import unittest,copy
from math import comb
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
from test_bot2_joint_context_pilot import D,A
from bot2_moomoo_readonly import BENCHMARKS
import test_bot2_joint_context_pilot as fixtures
import bot2_representative_breadth as b

class SampleBreadth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.s=snapshot();cls.p=b.plan(cls.s,PUB,PRIOR)
    def test_nested_fixed_and_exact_strata(self):
        self.assertEqual(tuple(map(len,self.p['strata'])),(100,)*5)
        self.assertEqual(len({s for h in self.p['strata'] for s in h}),500)
        self.assertEqual(self.p,b.plan(self.s,PUB,PRIOR));self.assertFalse(self.p['sector_cap_metadata_verified'])
    def test_exact_census_and_missing(self):
        self.assertEqual(b._interval(100,100,21),(21,21));self.assertEqual(b._interval(100,0,0),(0,100))
        for x in range(11):self.assertTrue(b._interval(20,10,x)[0]<=b._interval(20,10,x)[1])
    def test_small_population_exact_coverage(self):
        # Exhaustively verify marginal tail risk <=1/100 under SRS.
        N,n=12,5;den=comb(N,n)
        for K in range(N+1):
            outside=0
            for x in range(max(0,n-(N-K)),min(n,K)+1):
                a,z=b._interval(N,n,x)
                if not a<=K<=z:outside+=comb(K,x)*comb(N-K,n-x)
            self.assertLessEqual(100*outside,den)
    def test_unknown_signs_not_flat_and_no_hard_pass(self):
        r=b.review_signs(self.s,PUB,PRIOR,D,dict.fromkeys(N));v=r['variants']['150']['stress']['0']
        self.assertEqual(v['market']['hard_bounds'],[0,500]);self.assertEqual(v['market']['nominal95_bounds'],[0,500]);self.assertEqual(v['quality_targets']['50']['nominal95']['unknown_count'],26)
        self.assertEqual(r['original_peer_gate_pass_targets'],0)
    def test_all_positive_sample_not_original_gate(self):
        names={s for h in self.p['strata'] for s in h[:30]};sg={s:1 if s in names else None for s in N}
        r=b.review_signs(self.s,PUB,PRIOR,D,sg,reference=dict.fromkeys(N,1));p=r['variants']['150']['stress']['0']
        self.assertEqual(p['quality_targets']['65']['hard']['unknown_count'],26)
        self.assertEqual(p['quality_targets']['65']['nominal95']['pass_count'],26)
        self.assertEqual(r['original_peer_gate_pass_targets'],0);self.assertFalse(r['execution_admitted'])
        z=r['variants']['150']['stress']['100'];self.assertEqual(z['quality_targets']['65']['nominal95']['unknown_count'],26)
    def test_reference_cannot_change_proxy_or_conceal_false_pass(self):
        sg=dict.fromkeys(N,1);x=b.review_signs(self.s,PUB,PRIOR,D,sg,reference=dict.fromkeys(N,-1));y=b.review_signs(self.s,PUB,PRIOR,D,sg)
        a=x['variants']['150']['stress']['0']['quality_targets']['65']['nominal95'];c=y['variants']['150']['stress']['0']['quality_targets']['65']['nominal95']
        self.assertEqual(a['pass_count'],c['pass_count']);self.assertEqual(a['reference_false_pass'],26);self.assertEqual(c['reference_unknown_pass'],26)
        self.assertEqual(a['qualified_reference_false'],26);self.assertEqual(c['qualified_reference_unknown'],26)
    def test_per_stratum_support_not_total_coverage_and_primary_stress(self):
        names={s for h in self.p['strata'][1:] for s in h[:30]};sg={s:1 if s in names else None for s in N}
        r=b.review_signs(self.s,PUB,PRIOR,D,sg,reference=dict.fromkeys(N,1))
        p=r['variants']['150']['stress']['0']
        self.assertEqual(p['market']['observed'],120);self.assertFalse(p['market']['strata_support_pass'])
        self.assertEqual(p['quality_targets']['50']['nominal95']['qualified_pass_count'],0)
        self.assertEqual(r['primary_error_stress_pct'],20)
        v=r['variants']['150']['stress']['20']['market']
        self.assertLessEqual(v['hard_bounds'][0],p['market']['hard_bounds'][0])
        self.assertGreaterEqual(v['hard_bounds'][1],p['market']['hard_bounds'][1])
    def test_target_exclusion_and_full_census(self):
        target=self.p['strata'][0][0];v=b._bounds(self.p['strata'],500,dict.fromkeys(N,1),target,0)
        self.assertEqual((v['population'],v['sampled'],v['hard_bounds'],v['nominal95_bounds']),(499,499,[499,499],[499,499]))
    def test_foreign_directions_and_boolean_rejected(self):
        for sg in ({'BAD':1},dict(dict.fromkeys(N,1),**{N[0]:True})):
            with self.assertRaises(ValueError):b.review_signs(self.s,PUB,PRIOR,D,sg)
    def test_context_conflicts_and_separate_benchmark_vote(self):
        fixtures.JointContext.setUpClass();f=fixtures.JointContext()
        r=b.review_context(self.s,PUB,PRIOR,D,A,f.receipts('mm',sign=-1),f.receipts('iex'),sip=f.receipts('sip'))
        self.assertEqual(r['variants']['150']['known'],0);self.assertEqual(r['benchmark_vote_only']['known'],0)
        self.assertFalse(r['benchmark_vote_only']['estimates_market_breadth'])
