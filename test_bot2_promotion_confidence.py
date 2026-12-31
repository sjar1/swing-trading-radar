"""Synthetic, credential-free promotion continuity tests."""
import json, unittest
from test_bot2_rolling_top50 import engine, D, M, S, N, rows, PUB, PRIOR
from test_bot2_rolling_top50_review import frozen, anchor
from bot2_rolling_top50_review import review
from bot2_promotion_confidence import PromotionAudit

class PromotionConfidence(unittest.TestCase):
    def setUp(self):
        self.e=engine();self.s=frozen();self.name=N[-1]
    def anchors(self,*,remove_mid=False):
        e=self.e;n=self.name
        a={d:anchor(e,d) for d in (D-15*M,D-10*M,D-5*M)}
        a[D]=anchor(e,D,10.2,overrides={n:10.8})
        a[D+5*M]=anchor(e,D+5*M,10.2,overrides={n:10.8},
                        miss_ix=(n,) if remove_mid else (),miss_mm=(n,) if remove_mid else ())
        a[D+10*M]=anchor(e,D+10*M,10.2,overrides={n:10.8})
        return a
    def go(self,anchors,h,through=D+10*M):
        return review(self.s,PUB,PRIOR,through,{k:v for k,v in anchors.items() if k<=through},h,promotion_audit=True)
    def test_first_promotion_vs_two_complete_cutoffs(self):
        r=self.go(self.anchors(),{D:rows(self.name,range(24)),D+5*M:rows(self.name,range(29))},D+5*M)
        p=r['promotion_continuity_audit'];g=p['lanes']['iex/open']
        self.assertEqual(g['joint_now'],2);self.assertEqual(g['joint_two_consecutive'],1)
        self.assertEqual(p['slots'][0]['categories']['first_live_selection'],1)
        self.assertEqual(p['slots'][0]['categories']['warmup_first_refresh'],49)
        self.assertEqual(g['groups']['first_live_selection']['joint_now_only'],1)
        self.assertEqual(g['favorable_breadth_two_consecutive']['65'],1)
        self.assertNotIn(self.name,json.dumps(p))
        self.assertFalse(p['execution_admitted'])
    def test_missing_target_record_resets_continuity(self):
        h={D:rows(self.name,range(24)),D+10*M:rows(self.name,range(34))}
        g=self.go(self.anchors(),h)['promotion_continuity_audit']['lanes']['iex/open']
        self.assertEqual(g['joint_now'],2);self.assertEqual(g['joint_two_consecutive'],0)
        self.assertEqual(g['unavailable_target_slots'],50)
        self.assertEqual(g['expected'],150)
    def test_removed_and_returning_never_carry_readiness(self):
        h={D:rows(self.name,range(24)),D+10*M:rows(self.name,range(34))}
        p=self.go(self.anchors(remove_mid=True),h)['promotion_continuity_audit']
        self.assertEqual(p['slots'][2]['categories']['returning_after_absence'],1)
        g=p['lanes']['iex/open'];self.assertEqual(g['joint_two_consecutive'],0)
        self.assertEqual(g['groups']['returning_after_absence']['joint_now_only'],1)
    def test_source_change_not_same_lane(self):
        h={D:rows(self.name,range(24)),D+5*M:rows(self.name,range(29),source='moomoo_cur_kline')}
        p=self.go(self.anchors(),h,D+5*M)['promotion_continuity_audit']
        for k in ('iex/open','moomoo_cur_kline/open'):
            self.assertEqual(p['lanes'][k]['joint_now'],1)
            self.assertEqual(p['lanes'][k]['joint_two_consecutive'],0)
    def test_late_bar_cannot_preserve_continuity(self):
        rr=rows(self.name,range(29));rr[-1]['received_at']=D+5*M+S
        p=self.go(self.anchors(),{D:rows(self.name,range(24)),D+5*M:rr},D+5*M)['promotion_continuity_audit']
        self.assertEqual(p['lanes']['iex/open']['joint_now'],1)
        self.assertEqual(p['lanes']['iex/open']['joint_two_consecutive'],0)
    def test_base_review_unchanged_and_missing_not_zero_outcome(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2)}
        base=review(self.s,PUB,PRIOR,D,a)
        enhanced=review(self.s,PUB,PRIOR,D,a,promotion_audit=True)
        p=enhanced.pop('promotion_continuity_audit');self.assertEqual(base,enhanced)
        self.assertEqual(p['lanes']['iex/open']['unavailable_target_slots'],50)
        self.assertFalse(p['actual_outcomes_available'])
    def test_skip_and_duplicate_rejected(self):
        e=self.e;p=PromotionAudit(e)
        e.refresh(D+5*M)
        with self.assertRaises(ValueError):p.observe(D+5*M,None)
        e=engine();p=PromotionAudit(e);e.refresh(D);p.observe(D,None)
        with self.assertRaises(ValueError):p.observe(D,None)
    def test_missing_peer_cannot_be_ready(self):
        a={D-15*M:anchor(self.e,D-15*M),D:anchor(self.e,D,10.2,miss_ix=N[50:],miss_mm=N[50:])}
        p=self.go(a,{D:rows(N[0],range(24))},D)['promotion_continuity_audit']
        g=p['lanes']['iex/open'];self.assertEqual(g['joint_now'],0)
        self.assertEqual(g['missing_joint_inputs'],50)
    def test_reference_risk_compares_locked_one_vs_two_cutoff_sets(self):
        from test_bot2_rolling_reference_review import reference
        a={k:v for k,v in self.anchors().items() if k<=D+5*M}
        h={D:rows(self.name,range(24)),D+5*M:rows(self.name,range(29))}
        refs={D:reference(self.e,D,-1),D+5*M:reference(self.e,D+5*M,1)}
        kw=dict(mature_references=refs,reference_audit_at=D+26*M)
        base=review(self.s,PUB,PRIOR,D+5*M,a,h,**kw)
        both=review(self.s,PUB,PRIOR,D+5*M,a,h,promotion_audit=True,**kw)
        p=both.pop('promotion_continuity_audit');self.assertEqual(base,both)
        g=p['lanes']['iex/open']['mature_reference_risk']
        self.assertEqual(g['joint_now']['65']['ref_fail_proxy_pass'],1)
        self.assertEqual(g['joint_now']['65']['ref_pass_proxy_pass'],1)
        self.assertEqual(g['joint_two_consecutive']['65']['ref_fail_proxy_pass'],0)
        self.assertEqual(g['joint_two_consecutive']['65']['ref_pass_proxy_pass'],1)
        self.assertEqual(p['reference_status_counts'],{'supplied_mature':2})
    def test_no_mature_reference_never_confirmed(self):
        a={k:v for k,v in self.anchors().items() if k<=D+5*M}
        h={D:rows(self.name,range(24)),D+5*M:rows(self.name,range(29))}
        r=review(self.s,PUB,PRIOR,D+5*M,a,h,promotion_audit=True,
                 mature_references={},reference_audit_at=D+20*M)
        p=r['promotion_continuity_audit']
        self.assertEqual(p['reference_status_counts'],{'missing_mature':1,'not_yet_mature':1})
        g=p['lanes']['iex/open']['mature_reference_risk']
        self.assertEqual(g['joint_now']['65']['ref_unknown_proxy_pass'],2)
        self.assertEqual(g['joint_two_consecutive']['65']['ref_unknown_proxy_pass'],1)
