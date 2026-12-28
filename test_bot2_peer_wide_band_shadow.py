import unittest
from copy import deepcopy
from test_bot2_peer_breadth import sample
from test_bot2_expansion import T,M,SYM
import bot2_peer_breadth as p
from bot2_peer_wide_band_shadow import context_envelope,envelope_direction,shadow,opportunity_bounds


def q(t,b,a):return {'t':t.isoformat(),'bp':b,'ap':a,'bs':100,'as':100}


class WideBandShadow(unittest.TestCase):
    def test_wide_is_context_only_and_overlap_abstains(self):
        a,status=context_envelope([q(T-M/60,10,10.1)],T)
        self.assertEqual(status,'wide_context_only');self.assertEqual(a,(10,10.1))
        self.assertEqual(envelope_direction(None,None,a,(11,11.2)),1)
        self.assertIsNone(envelope_direction(None,None,a,(10.05,11)))
        self.assertEqual(context_envelope([q(T-M/60,10,10.01)],T)[1],'fresh')
        self.assertEqual(context_envelope([q(T,10,10.1)],T),(None,'no_prior_quote'))
        self.assertEqual(context_envelope([q(T-M/60,10,10.1),q(T-M/120,10.2,10.1)],T),(None,'invalid_quote'))
        self.assertEqual(context_envelope([q(T-M/60,10,10.1),q(T-M/60,10.1,10.2)],T),(None,'ambiguous_latest_quote'))
        with self.assertRaises(ValueError):context_envelope([q(T+M/60,10,10.1)],T)

    def test_actual_wide_band_hypothesis_keeps_false_pass_explicit(self):
        f,m,n=sample();t=T+25*M;left=p.directions(f,m,n,T+24*M)
        right={t.isoformat():{'minute':{s:1 if s in SYM[:200] else -1 for s in SYM}}}
        raw={t-15*M:{s:[q(t-15*M-M/60,10,10.1)] for s in SYM},t:{s:[q(t-M/60,11,11.1)] for s in SYM}}
        before=deepcopy((m,n,raw));z=shadow(f,left,right,m,n,raw,[t]);a=z['evaluation']['groups']['universe']['alternatives']
        self.assertEqual(a['quote_band_hybrid']['coverage']['target_gate_pass'],0)
        self.assertEqual(a['wide_context_band_hybrid']['coverage']['target_gate_pass'],500)
        self.assertEqual(a['wide_context_band_hybrid']['directional_risk']['50']['cells']['ref_fail_proxy_pass'],500)
        self.assertEqual((m,n,raw),before);self.assertNotIn(SYM[0],str(z))

    def test_marginal_bound_no_evidence_of_recovery(self):
        z={'status':'measured','quote_capture':{'sampled_boundaries':3,'unique_endpoints':6},'quote_pair_support':{
            'universe':{'original_present':{'neither_fresh':214,'one_fresh':130},'original_missing':{'expected_pairs':982}},
            'quality_cohort':{'original_present':{'neither_fresh':7,'one_fresh':16},'original_missing':{'expected_pairs':15}}},
            'group_endpoint_status':{'universe':{'wide_quote':869},'quality_cohort':{'wide_quote':21}},
            'sampled':{'universe':{'quote_band_hybrid':{'distinct':{'recovered_proxy':158}}},'quality_cohort':{'quote_band_hybrid':{'distinct':{'recovered_proxy':9}}}}}
        b=opportunity_bounds(z);u=b['groups']['universe']
        self.assertEqual(u['wide_endpoints_in_unresolved_pairs_bounds'],[153,869]);self.assertEqual(u['unresolved_pairs_containing_wide_endpoint_bounds'],[77,824])
        self.assertEqual(u['additional_direction_proxy_bounds'],[0,824]);self.assertEqual(b['groups']['quality_cohort']['additional_direction_proxy_bounds'],[0,6])
        z['quote_capture']['unique_endpoints']=5;self.assertEqual(opportunity_bounds(z)['status'],'unavailable')
