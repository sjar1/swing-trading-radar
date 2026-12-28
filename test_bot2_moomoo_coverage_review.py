import copy
import unittest
from datetime import timedelta
from unittest.mock import Mock,patch
from bot2_moomoo_coverage_review import complement_bounds,review,review_cohort
from bot2_moomoo_pilot_run import REFERENCE,collect
from test_bot2_moomoo_pilot_run import responses
from bot2_moomoo_readonly import BENCHMARKS

class CoverageReview(unittest.TestCase):
    def test_sharp_bounds(self):
        self.assertEqual(complement_bounds(275,70,274),dict(new_min=204,new_max=205,union_min=274,union_max=275,overlap_min=69,overlap_max=70))
        self.assertEqual(complement_bounds(10,0,10)['new_min'],10)
        self.assertEqual(complement_bounds(10,10,4)['new_max'],0)
    def test_invalid_counts_fail_closed(self):
        for args in [(275,276,1),(2,-1,2),(2,False,1),(2,1.0,1),(-1,0,0)]:
            with self.subTest(args=args),self.assertRaises(ValueError):complement_bounds(*args)
    def pair(self):
        c=Mock();c.read.side_effect=responses
        p=collect(c,now=lambda:REFERENCE+timedelta(minutes=15))
        r={'mode':'PAPER_DRY_RUN','orders_submitted':0,'status':'partial','session':p['session'],'through':(REFERENCE-timedelta(minutes=1)).isoformat(),'captured_at':REFERENCE.isoformat(),'feeds':{k:{'quality':{'proxy_minutes':{s:1 for s in BENCHMARKS}}} for k in ('iex','sip')}}
        return p,r
    def test_empty_is_not_profit_or_executable(self):
        p,r=self.pair();v=review(p,r);self.assertEqual(v['totals']['open_label']['moomoo'],0);self.assertEqual(v['totals']['open_label']['new_max'],0);self.assertFalse(v['executable'])
    def test_tampered_reference_or_partial_request_rejected(self):
        p,r=self.pair();r['through']=REFERENCE.isoformat()
        with self.assertRaises(ValueError):review(p,r)
        p,r=self.pair();p['successful'].pop()
        with self.assertRaises(ValueError):review(p,r)
        p,r=self.pair();p['minute']['DIA']['retrospective_reference_window']['close_label']['counts']['missing']=274
        with self.assertRaises(ValueError):review(p,r)
    def test_current_release_does_not_become_asof(self):
        p,r=self.pair();r['captured_at']=(REFERENCE+timedelta(minutes=20)).isoformat()
        with self.assertRaises(ValueError):review(p,r)

class CohortCoverageReview(unittest.TestCase):
    pair=CoverageReview.pair
    def cohort_fixture(self):
        from bot2_moomoo_cohort_pilot import digest_names
        from bot2_data_confidence import snapshot_id
        from test_bot2_moomoo_cohort_pilot import N,C
        prev,ref=self.pair()
        raw=b'{"synthetic":true}'
        ref.update(snapshot_id=snapshot_id({"synthetic":True}),quality_cohort={'symbols':list(C)})
        for feed in ('iex','sip'):
            ref['feeds'][feed]['quality']['quality_cohort']=dict(expected_minutes=7150,valid_minutes=5900,expected_five_minute_blocks=1430,blocks={'agreement':500,'native_only':900,'missing_both':30})
        ref['feeds']['sip']['quality']['prior_sip_cohort_receipt']={'data':{'roster_digest':digest_names(C)}}
        p=dict(schema='bot2_moomoo_cohort_pilot_v1',status='completed_diagnostic_only',mode='READ_ONLY_DATA_DIAGNOSTIC',orders_submitted=0,admitted_for_execution=False,attempted=35,successful=35,max_requests=35,retrospective_reference_not_asof=True,session=ref['session'],started_at=(REFERENCE+timedelta(minutes=20)).isoformat(),reference_cutoff_exclusive=REFERENCE.isoformat(),frozen_artifact='18044576332',roster_sha256=digest_names(N),cohort_sha256=digest_names(C))
        p['benchmarks']={s:{'reference_window':copy.deepcopy(prev['minute'][s]['retrospective_reference_window'])} for s in BENCHMARKS}
        p['cohort']={'reference_window':{'symbols_expected':26,'symbols_attempted_or_returned':26,'labels':{l:dict(expected_minutes=7150,valid_minutes=7124,missing_unrequested_minutes=0,counts={'valid':7124,'missing':26},expected_five_minute_blocks=1430,complete_five_minute_blocks=1404) for l in ('open_label','close_label')}}}
        p['snapshot_batches']=[{'expected':400},{'expected':104}]
        p['snapshots']={k:dict(expected=n,recent_snapshot=0,independently_timed_bbo=0,counts={'missing':n}) for k,n in [('universe',500),('cohort',26),('benchmarks',4)]}
        ctx=patch('bot2_moomoo_cohort_pilot.frozen_rosters',return_value=(N,C))
        return p,ref,prev,raw,ctx

    def test_frozen_cohort_bounds_and_no_universe_inference(self):
        p,r,v,raw,ctx=self.cohort_fixture()
        with ctx:
            x=review_cohort(p,r,v,raw)
        self.assertEqual(x['cohort']['open_label']['potential_vs_iex']['new_min'],1224)
        self.assertEqual(x['cohort']['open_label']['potential_vs_iex']['new_max'],1250)
        self.assertEqual(x['universe_minute_coverage'],'not_requested')
        self.assertEqual(x['independent_sessions'],1)
        self.assertFalse(x['executable'])
        self.assertTrue(all(all(b['same_count_by_label'].values()) for b in x['benchmarks'].values()))

    def test_incomplete_and_tampered_roster_fail(self):
        for key,value in [('attempted',34),('cohort_sha256','wrong'),('roster_sha256','wrong'),('frozen_artifact','wrong')]:
            p,r,v,raw,ctx=self.cohort_fixture();p[key]=value
            with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)
        p,r,v,raw,ctx=self.cohort_fixture();r['snapshot_id']='wrong'
        with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)
        p,r,v,raw,ctx=self.cohort_fixture();r['quality_cohort']['symbols'].reverse()
        with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)

    def test_missing_outcomes_and_unverified_bbo_fail_closed(self):
        p,r,v,raw,ctx=self.cohort_fixture()
        p['cohort']['reference_window']['labels']['open_label']['missing_unrequested_minutes']=275
        with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)
        p,r,v,raw,ctx=self.cohort_fixture();p['snapshots']['universe']['independently_timed_bbo']=500
        with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)
        p,r,v,raw,ctx=self.cohort_fixture();p['cohort']['reference_window']['labels']['open_label']['complete_five_minute_blocks']=1431
        with ctx,self.assertRaises(ValueError):review_cohort(p,r,v,raw)

if __name__=='__main__':unittest.main()
