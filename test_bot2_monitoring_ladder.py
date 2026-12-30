import unittest,copy
from datetime import timedelta
from test_bot2_ranked_data_challenger import snapshot,PUB,PRIOR,O,N
import bot2_monitoring_ladder as l
import test_bot2_joint_context_pilot as fixtures
from test_bot2_joint_input_readiness import rows
from bot2_joint_input_readiness import review_ladder

class MonitoringLadder(unittest.TestCase):
    def test_original_cohort_nested_quota(self):
        s=snapshot();p=l.plan(s,PUB,PRIOR);last=()
        for n,u in zip(l.TIERS,(60,84,134,184,284)):
            g=p['tiers'][str(n)];self.assertEqual(g['names'][:len(last)],last);last=g['names']
            self.assertEqual(len(last),n);self.assertEqual(g['nominal_units'],u)
        self.assertFalse(p['subscription_authorized']);self.assertEqual(p['active_research_tier'],26)
    def test_quota_does_not_resize_tier(self):
        p=l.plan(snapshot(),PUB,PRIOR);a=l.capacity(p,100)['tiers']
        self.assertTrue(a['50']['whole_tier_fits']);self.assertFalse(a['100']['whole_tier_fits']);self.assertEqual(a['100']['selected'],100)
        self.assertEqual(a['100']['quota_shortfall'],50)
    def test_roster_shortfall_stays_explicit(self):
        s=snapshot()
        for x in N[100:]:
            for day in s['volumes'][x]:day[0]=None
        p=l.plan(s,PUB,PRIOR);self.assertEqual(p['tiers']['250']['shortfall'],150)
        self.assertFalse(l.capacity(p,300)['tiers']['250']['whole_tier_fits'])
    def test_actual_prior_count(self):
        s=snapshot();a=l.prior_support(s,PUB,PRIOR)['tiers']['50'];self.assertEqual(a['positive_prior_native_blocks'],a['expected_prior_native_blocks'])
        self.assertEqual(a['all14_positive_symbol_blocks'],a['expected_all14_symbol_blocks'])
    def test_joint_ladder_same_receipts_no_expansion_of_original(self):
        from test_bot2_joint_context_pilot import D,A
        fixtures.JointContext.setUpClass();f=fixtures.JointContext();s=copy.deepcopy(f.snap);s['window']['entry_start']=D.isoformat()
        p=l.plan(s,PUB,PRIOR);base=p['tiers']['26']['names'][0];new=p['tiers']['50']['names'][-1]
        r=review_ladder(s,PUB,PRIOR,D,A,f.receipts('mm'),f.receipts('iex'),rows(base)+rows(new))
        def val(k):return r['tiers'][k]['lanes']['closed_minute_watermark']['groups']['iex/open']['stages']['joint_peer_coverage']
        self.assertEqual(val('26'),1);self.assertEqual(val('50'),2);self.assertEqual(val('250'),2)
        self.assertTrue(all(v['required_other_peers']==375 for v in r['tiers'].values()))
        self.assertFalse(r['execution_admitted'])
