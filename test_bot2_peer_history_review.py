import copy
import unittest
from test_bot2_peer_breadth import sample
from test_bot2_expansion import T,M
import bot2_peer_breadth as breadth
import bot2_data_confidence as confidence
import bot2_data_cohort as cohort
import bot2_sip_commitment as sip
import bot2_peer_history_review as review


def fixture():
    f,m,n=sample();through=T+24*M
    selected=cohort.rank(f)
    r=dict(mode='PAPER_DRY_RUN',orders_submitted=0,raw_retention='temporary_runner_only',
           session=f['window']['date'],status='partial',through=through.isoformat(),
           captured_at=(T+45*M).isoformat(),snapshot_id=confidence.snapshot_id(f),
           quality_cohort={'symbols':selected},feeds={})
    directions=breadth.directions(f,m,n,through)
    sole={}
    for feed in ('iex','sip'):
        q=dict(expected_minutes=500*25,quality_cohort={'expected_minutes':26*25},
               entry_window_audit={'status':'ok','data':confidence.entry_window_audit(f,m,n,feed,through,sole if feed=='iex' else None)},
               peer_breadth={'status':'ok','data':breadth.aggregate(f,directions)})
        r['feeds'][feed]={'status':'ok','quality':q}
    r['peer_breadth_matched']={'status':'ok','data':breadth.matched(f,directions,directions,sole)}
    h={s:[[100]*78 for _ in range(14)] for s in selected}
    r['feeds']['sip']['quality']['prior_sip_cohort_receipt']={'status':'ok','data':sip.prior_receipt(f,h,selected)}
    return f,r


class PeerHistoryReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.f,cls.r=fixture()

    def test_good_and_two_distinct_receipts(self):
        result=review.capture_audit(self.r,self.f)
        self.assertEqual(result['receipt']['positive'],28392)
        second=copy.deepcopy(self.r);second['captured_at']=(T+46*M).isoformat()
        self.assertEqual(review.repeated(self.r,second,self.f)['status'],'matched')
        with self.assertRaises(ValueError):review.repeated(self.r,self.r,self.f)

    def test_missing_not_zero(self):
        a=copy.deepcopy(self.r);a['feeds']['sip']['quality'].pop('prior_sip_cohort_receipt')
        self.assertEqual(review.capture_audit(a,self.f)['receipt']['status'],'unavailable')
        second=copy.deepcopy(self.r);second['captured_at']=(T+46*M).isoformat()
        self.assertEqual(review.repeated(a,second,self.f)['status'],'unavailable')

    def test_gate_and_partition_fail_closed(self):
        a=copy.deepcopy(self.r);a['feeds']['iex']['quality']['peer_breadth']['data']['groups']['universe']['strict_peer_gate_pass']=1
        with self.assertRaises(ValueError):review.capture_audit(a,self.f)
        b=copy.deepcopy(self.r);b['peer_breadth_matched']['data']['groups']['universe']['native_direction_pairs']['agree']+=1
        with self.assertRaises(ValueError):review.capture_audit(b,self.f)

    def test_receipt_bound_and_identity(self):
        a=copy.deepcopy(self.r);a['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']['by_day'][0]['positive']=1
        with self.assertRaises(ValueError):review.capture_audit(a,self.f)
        b=copy.deepcopy(self.r);b['snapshot_id']='0'*64
        with self.assertRaises(ValueError):review.capture_audit(b,self.f)

    def test_risk_validation_and_legacy_availability(self):
        current=review.capture_audit(self.r,self.f)['matched']
        self.assertTrue(current['directional_risk_available'])
        a=copy.deepcopy(self.r)
        risk=a['peer_breadth_matched']['data']['groups']['universe']['directional_risk']['60']['iex_native_bounds']
        risk['boundaries']['any_proxy_pass']=100
        with self.assertRaises(ValueError):review.capture_audit(a,self.f)
        b=copy.deepcopy(self.r)
        risk=b['peer_breadth_matched']['data']['groups']['universe']['directional_risk']['60']['iex_native_bounds']
        risk['cells']['ref_unknown_proxy_pass']-=1
        risk['cells']['ref_pass_proxy_pass']+=1
        with self.assertRaises(ValueError):review.capture_audit(b,self.f)
        c=copy.deepcopy(self.r)
        c['peer_breadth_matched']['data']['groups']['universe']['sole_peer_headroom']['60']['native_coverage_gate_pass']=1
        with self.assertRaises(ValueError):review.capture_audit(c,self.f)
        legacy=copy.deepcopy(self.r);data=legacy['peer_breadth_matched']['data']
        data.pop('directional_risk_version')
        for row in data['groups'].values():
            row.pop('directional_risk');row.pop('sole_peer_headroom')
        self.assertFalse(review.capture_audit(legacy,self.f)['matched']['directional_risk_available'])

    def test_legacy_joint_bounds_exhaustive_small_tables(self):
        from itertools import combinations_with_replacement
        from collections import defaultdict
        # All nonnegative integer 3x3 tables totaling three slots.
        groups=defaultdict(list)
        for indices in combinations_with_replacement(range(9),3):
            v=tuple(indices.count(i) for i in range(9))
            r=tuple(sum(v[i:i+3]) for i in (0,3,6))
            c=tuple(sum(v[i::3]) for i in range(3))
            groups[(r,c,v[0]+v[4],v[1]+v[3])].append(v)
        for (r,c,a,d),tables in groups.items():
            b=review.legacy_joint_bounds(dict(zip(breadth.STATES,r)),dict(zip(breadth.STATES,c)),a,d,1,3)
            for i,key in enumerate(breadth.CELLS):
                self.assertEqual(b['cells'][key],[min(v[i] for v in tables),max(v[i] for v in tables)])
            for event,keys in breadth.EVENTS.items():
                counts=[sum(v[breadth.CELLS.index(k)] for k in keys) for v in tables]
                self.assertEqual(b['event_slots'][event],[min(counts),max(counts)])
        with self.assertRaises(ValueError):
            review.legacy_joint_bounds(dict(pass_=0,fail=0,unknown=3),dict(zip(breadth.STATES,(0,0,3))),0,0,1,3)
        with self.assertRaises(ValueError):
            review.legacy_joint_bounds(dict(zip(breadth.STATES,(3,0,0))),dict(zip(breadth.STATES,(0,3,0))),3,0,1,3)

    def test_session_risk_deduplicates_and_does_not_infer_no_pass(self):
        a=review.capture_audit(self.r,self.f)
        a['status']='closed'  # small synthetic validated result, selector only
        day=a['session'];after='2026-12-29'
        b=copy.deepcopy(a);b['session']=after
        exact=review.summarize_closed_risk([a,a],[day,after])
        self.assertEqual(exact['exact_sessions'],[day])
        self.assertEqual(exact['missing_exact_sessions'],[after])
        self.assertFalse(exact['independent_session_replication_available'])
        key='universe/60/iex_native_bounds'
        self.assertEqual(exact['families'][key]['days_with_unresolved_pass'],1)
        self.assertIsNone(exact['families'][key]['worst_daily_false_pass_rate'])
        two=review.summarize_closed_risk([a,b],[day,after])
        self.assertEqual(two['families'][key]['measured_days'],2)
        self.assertTrue(two['independent_session_replication_available'])
        conflicting=copy.deepcopy(a)
        conflicting['matched']['groups']['universe']['thresholds']['60']['sip_unknown']+=1
        out=review.summarize_closed_risk([a,conflicting],[day,after])
        self.assertEqual(out['conflicting_sessions'],[day]);self.assertEqual(out['exact_sessions'],[])
        partial=review.capture_audit(self.r,self.f)
        self.assertEqual(review.summarize_closed_risk([partial],[day])['partial_only'],[day])
        with self.assertRaises(ValueError):
            review.review_closed_risk([(dict(self.r,status='closed'),self.f)],[day])
