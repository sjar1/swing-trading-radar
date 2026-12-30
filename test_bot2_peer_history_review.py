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

    def test_impossible_partial_support_bucket_counts(self):
        # Ten missing observations cannot leave ten slots each missing
        # at least two days, even though the 14-day count is plausible.
        day=[{'positive':100} for _ in range(14)]
        day[0]['positive']=90
        with self.assertRaisesRegex(ValueError,'total positive'):
            review.validate_prior_support(day,{'10':100,'12':100,'13':90,'14':90},100)
        self.assertEqual(review.validate_prior_support(day,{'10':100,'12':100,'13':100,'14':90},100),1390)

    def test_impossible_day_margin(self):
        day=[{'positive':100} for _ in range(14)]
        day[0]['positive']=0
        # Only 50 slots have 13 or more days; total positive count fits
        # buckets, but 50 all-14 slots force >=50 positives every day.
        day[1]['positive']=100
        with self.assertRaisesRegex(ValueError,'day margins'):
            review.validate_prior_support(day,{'10':100,'12':100,'13':50,'14':50},100)

    def test_feasible_random_histories_are_not_rejected(self):
        from random import Random
        rand=Random(30)
        for _ in range(100):
            n=rand.randrange(1,30)
            p=rand.random()
            matrix=[[rand.random()<p for _ in range(n)] for _ in range(14)]
            days=[{'positive':sum(row)} for row in matrix]
            degree=[sum(column) for column in zip(*matrix)]
            support={str(k):sum(v>=k for v in degree) for k in (10,12,13,14)}
            self.assertEqual(review.validate_prior_support(days,support,n),sum(degree))

    def test_equal_fingerprint_contradicts_positive_count(self):
        b=copy.deepcopy(self.r);b['captured_at']=(T+46*M).isoformat()
        x=b['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']
        x['by_day'][0]['positive']-=1;x['slot_support']['14']-=1
        self.assertEqual(review.capture_audit(b,self.f)['receipt']['positive'],28391)
        with self.assertRaisesRegex(ValueError,'day digest'):
            review.repeated(self.r,b,self.f)

    def test_equal_history_contradicts_support(self):
        a=copy.deepcopy(self.r);b=copy.deepcopy(self.r)
        b['captured_at']=(T+46*M).isoformat()
        for r in (a,b):
            z=r['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']
            z['by_day'][0]['positive']-=1;z['by_day'][1]['positive']-=1
        x=a['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']
        y=b['feeds']['sip']['quality']['prior_sip_cohort_receipt']['data']
        x['slot_support']['14']-=2
        y['slot_support']['14']-=1;y['slot_support']['13']-=1
        with self.assertRaisesRegex(ValueError,'different slot support'):
            review.repeated(a,b,self.f)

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

    def test_rollover_receipt_binds_roster_and_old_publication(self):
        from test_bot2_sip_commitment import fixture as prior_fixture
        from test_bot2_expansion import SYM,bar
        f,n,h,b,comm,later,new=prior_fixture()
        old=SYM[:27];removed=n[0];added='ZZZ'
        f['volumes']={s:f['volumes'][s] for s in old}
        later['volumes']={s:later['volumes'][s] for s in old if s!=removed}
        later['volumes'][added]=f['volumes'][removed]
        opening=review.timestamp(later['window']['open']);close=opening+210*M
        later['window'].update(close=close.isoformat(),entry_end=(opening+165*M).isoformat(),flatten_start=(opening+180*M).isoformat())
        old_hist={s:h[n[0]] for s in old};old_native={s:b[n[0]] for s in old}
        new_hist={s:new[n[0]] for s in old+[added]}
        new_native={s:{opening+i*5*M:bar(v=2000) for i in range(42)} for s in later['volumes']}
        def report(snapshot,history,native,through,captured):
            rows={label:dict(status='ok',data=sip.create(snapshot,history,native,through,captured,roster))
                for label,roster in [('universe',sorted(snapshot['volumes'])),('quality_cohort',cohort.rank(snapshot))]}
            return dict(mode='PAPER_DRY_RUN',orders_submitted=0,status='closed',raw_retention='temporary_runner_only',
                session=snapshot['window']['date'],snapshot_id=confidence.snapshot_id(snapshot),
                quality_cohort={'symbols':cohort.rank(snapshot)},through=through.isoformat(),captured_at=captured.isoformat(),
                feeds={'sip':{'status':'ok','quality':{'sip_prior_commitments':rows}}})
        old_r=report(f,old_hist,old_native,T+389*M,T+411*M);old_pub=T+412*M
        new_r=report(later,new_hist,new_native,close-M,close+21*M);new_pub=close+22*M
        previous=old_r['feeds']['sip']['quality']['sip_prior_commitments']
        quality=new_r['feeds']['sip']['quality']
        quality['sip_prior_verification']={label:dict(status='ok',data=sip.verify_rolling(row['data'],f,later,new_hist,old_pub,label=label))
                                         for label,row in previous.items()}
        result=review.audit_rollover(old_r,f,old_pub,new_r,later,new_pub)
        u=result['groups']['universe'];q=result['groups']['quality_cohort']
        self.assertFalse(result['current_regular_session']);self.assertFalse(u['next_commitment']['regular_session_added'])
        self.assertEqual(u['reported_digest_status'],'matched');self.assertEqual(u['matched_overlap_symbols'],26)
        self.assertEqual(u['new_unverified_symbols'],[added]);self.assertEqual(u['removed_symbols'],[removed])
        self.assertEqual(q['matched_overlap_symbols'],25);self.assertEqual(q['new_unverified_symbols'],[SYM[26]])
        bad=copy.deepcopy(new_r)
        bad['feeds']['sip']['quality']['sip_prior_verification']['universe']['data']['matched_overlap_symbols']=27
        with self.assertRaisesRegex(ValueError,'roster, dates or publication'):
            review.audit_rollover(old_r,f,old_pub,bad,later,new_pub)
        with self.assertRaisesRegex(ValueError,'chronological'):
            review.audit_rollover(old_r,f,opening,new_r,later,new_pub)
        partial=copy.deepcopy(new_r);partial['status']='partial';partial['through']=(opening+24*M).isoformat()
        self.assertEqual(review.audit_rollover(old_r,f,old_pub,partial,later,new_pub)['groups']['universe']['reported_digest_status'],'unavailable')
        missing=copy.deepcopy(new_r);missing['feeds']['sip']['quality']['sip_prior_verification']['universe']={'status':'ok','data':{'status':'unavailable','reason':'prior frozen roster not recovered'}}
        self.assertEqual(review.audit_rollover(old_r,f,old_pub,missing,later,new_pub)['groups']['universe']['reported_digest_status'],'unavailable')
        # A short session with exactly the old roster must publish the same
        # 14-date commitment if its reread matched; corruption is observable.
        later['volumes']=copy.deepcopy(f['volumes'])
        new_native[removed]=new_native[added]
        same=report(later,new_hist,new_native,close-M,close+21*M)
        sq=same['feeds']['sip']['quality']
        sq['sip_prior_verification']={label:dict(status='ok',data=sip.verify_rolling(row['data'],f,later,new_hist,old_pub,label=label))
                                      for label,row in previous.items()}
        result=review.audit_rollover(old_r,f,old_pub,same,later,new_pub)
        self.assertEqual(result['groups']['universe']['matched_overlap_symbols'],27)
        sq['sip_prior_commitments']['universe']['data']['digest']='0'*64
        with self.assertRaisesRegex(ValueError,'same-roster digest conflict'):
            review.audit_rollover(old_r,f,old_pub,same,later,new_pub)
