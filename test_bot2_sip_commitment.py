import copy
import unittest
from datetime import timedelta
from test_bot2_expansion import T,M,SYM,DAY,bar,frozen
import bot2_sip_commitment as c
import bot2_expansion as x


def fixture():
    f=frozen();f['prior'].sort();f['window']=x.session_window(DAY,T)
    names=SYM[:26]
    hist={s:[[1000+i]*78 for i in range(14)] for s in names}
    native={s:{T+i*5*M:bar(v=2000) for i in range(78)} for s in names}
    comm=c.create(f,hist,native,T+389*M,T+411*M,names)
    later=copy.deepcopy(f)
    tomorrow=T+timedelta(days=1)
    later['window']=x.session_window(dict(DAY,date=tomorrow.date().isoformat()),tomorrow)
    later['frozen_at']=(tomorrow-M).isoformat();later['prior']=comm['opens']
    new={s:hist[s][1:]+[[2000]*78] for s in names}
    return f,names,hist,native,comm,later,new


class Commitment(unittest.TestCase):
    def test_match_and_no_raw(self):
        f,n,h,b,comm,later,new=fixture()
        self.assertNotIn('volumes',comm);self.assertNotIn('rows',comm)
        self.assertEqual(c.verify(comm,n,later,new,T+412*M)['status'],'matched')
    def test_changed_volume_or_missing_detected(self):
        f,n,h,b,comm,later,new=fixture();new[n[0]][-1][0]=None
        self.assertEqual(c.verify(comm,n,later,new,T+412*M)['status'],'mismatch')
    def test_roster_change_not_matched(self):
        f,n,h,b,comm,later,new=fixture()
        self.assertEqual(c.verify(comm,n[:-1]+[SYM[26]],later,new,T+412*M)['status'],'unavailable')
    def test_future_commitment_rejected(self):
        f,n,h,b,comm,later,new=fixture()
        with self.assertRaises(ValueError):c.verify(comm,n,later,new,T+1440*M)
    def test_sip_only_closed(self):
        f,n,h,b,comm,later,new=fixture()
        with self.assertRaises(ValueError):c.create(f,h,b,T+388*M,T+411*M,n)
        with self.assertRaises(ValueError):c.create(f,h,b,T+389*M,T+411*M,n,'iex')
        with self.assertRaises(ValueError):c.verify(comm,n,later,new,T+412*M,'iex')
    def test_short_session_excluded_from_rolling_prior(self):
        f,n,h,b,comm,later,new=fixture()
        f['window'].update(close=(T+210*M).isoformat(),entry_end=(T+165*M).isoformat(),flatten_start=(T+180*M).isoformat())
        v=c.create(f,h,b,T+209*M,T+231*M,n)
        self.assertEqual(v['opens'],f['prior']);self.assertFalse(v['regular_session_added'])
    def test_numeric_representation_and_missing(self):
        f,n,h,b,comm,later,new=fixture()
        h[n[0]][0][0]=1000.;a=c.digest(n,f['prior'],h)
        h[n[0]][0][0]=1000;self.assertEqual(a,c.digest(n,f['prior'],h))
        h[n[0]][0][0]=None;self.assertNotEqual(a,c.digest(n,f['prior'],h))


    def test_postopen_receipt_comparison_and_missing(self):
        f,n,h,b,comm,later,new=fixture()
        a=c.prior_receipt(f,h,n)
        self.assertEqual(a['slot_support']['14'],26*78)
        self.assertEqual(c.compare_receipts(a,a)['status'],'matched')
        h[n[0]][3][7]=None
        other=c.prior_receipt(f,h,n)
        diff=c.compare_receipts(a,other)
        self.assertEqual(diff['changed_days'],[f['prior'][3]])
        self.assertEqual(diff['second_complete_slots'],26*78-1)
        self.assertEqual(other['by_day'][3]['positive'],26*78-1)
        self.assertNotIn(n[0],str(other))
        with self.assertRaises(ValueError):c.prior_receipt(f,h,list(reversed(n)))
        with self.assertRaises(ValueError):c.prior_receipt(f,h,n,'iex')
        with self.assertRaises(ValueError):c.compare_receipts(a,dict(other,session='2026-12-25'))

    def test_rolling_roster_churn_exact_old_digest(self):
        f,n,h,b,_,later,new=fixture()
        roster=SYM;hist={s:h[n[0]] for s in roster}
        native={s:b[n[0]] for s in roster}
        comm=c.create(f,hist,native,T+389*M,T+411*M,roster)
        later['volumes'].pop(SYM[-1]);later['volumes']['ZZZ']=f['volumes'][SYM[-1]]
        hist2={s:new[n[0]] for s in roster}
        r=c.verify_rolling(comm,f,later,hist2,T+412*M)
        self.assertEqual(r['status'],'matched')
        self.assertEqual(r['matched_overlap_symbols'],499)
        self.assertEqual(r['new_unverified_symbols'],1)
        self.assertEqual(r['old_removed_symbols'],1)
        hist2.pop(SYM[-1])
        self.assertEqual(c.verify_rolling(comm,f,later,hist2,T+412*M)['status'],'unavailable')
        hist2[SYM[-1]]=[[1]*78]*14
        changed=c.verify_rolling(comm,f,later,hist2,T+412*M)
        self.assertEqual(changed['status'],'mismatch')
        self.assertEqual(changed['matched_overlap_symbols'],0)

    def test_audit_published_commitment_metadata_only(self):
        from bot2_data_cohort import rank
        from bot2_data_confidence import snapshot_id
        f,n,h,b,comm,later,new=fixture()
        report=dict(mode='PAPER_DRY_RUN',orders_submitted=0,status='closed',
            raw_retention='temporary_runner_only',session=f['window']['date'],
            snapshot_id=snapshot_id(f),quality_cohort={'symbols':rank(f)},
            through=(T+389*M).isoformat(),captured_at=(T+411*M).isoformat(),
            feeds={'sip':{'status':'ok','quality':{'sip_prior_commitments':{
                'quality_cohort':{'status':'ok','data':comm}}}}})
        r=c.audit_commitment(report,f,T+412*M,'quality_cohort')
        self.assertEqual(r['status'],'published_metadata_valid')
        self.assertFalse(r['history_values_verified'])
        self.assertEqual(c.audit_commitment(report,f,T+412*M,'universe')['status'],'unavailable')
        with self.assertRaises(ValueError):c.audit_commitment(report,f,T+410*M,'quality_cohort')
        for key,value in [('roster_digest','0'*64),('regular_session_added',False),
                          ('source_session','2020-01-01'),('opens',f['prior']),('digest','wrong')]:
            a=copy.deepcopy(report);a['feeds']['sip']['quality']['sip_prior_commitments']['quality_cohort']['data'][key]=value
            with self.assertRaises(ValueError):c.audit_commitment(a,f,T+412*M,'quality_cohort')
        with self.assertRaises(ValueError):c.audit_commitment(dict(report,status='partial'),f,T+412*M,'quality_cohort')

    def test_rolling_old_cohort_with_removed_symbol(self):
        from bot2_data_cohort import rank
        f,n,h,b,comm,later,new=fixture()
        removed=n[0];later['volumes'].pop(removed)
        later['volumes']['ZZZ']=f['volumes'][removed]
        self.assertNotIn(removed,rank(later))
        # A single shared recovery provides the old roster's missing member.
        r=c.verify_rolling(comm,f,later,new,T+412*M,label='quality_cohort')
        self.assertEqual(r['status'],'matched')
        self.assertEqual(r['matched_overlap_symbols'],25)
        self.assertEqual(r['new_unverified_symbols'],1)
        self.assertEqual(r['old_removed_symbols'],1)
        self.assertNotIn(removed,str(r))
        missing={s:v for s,v in new.items() if s!=removed}
        r=c.verify_rolling(comm,f,later,missing,T+412*M,label='quality_cohort')
        self.assertEqual(r['status'],'unavailable')
        self.assertEqual(r['matched_overlap_symbols'],0)

    def test_commitment_day_localization_and_legacy(self):
        f,n,h,b,comm,later,new=fixture()
        self.assertEqual(len(comm['by_day']),14)
        a=c.verify(comm,n,later,new,T+412*M)
        self.assertEqual(a['day_comparison']['changed_days'],[])
        new[n[0]][3][7]+=1
        new[n[0]][-1][0]=None
        a=c.verify(comm,n,later,new,T+412*M)
        self.assertEqual(a['status'],'mismatch')
        self.assertEqual([d['open'] for d in a['day_comparison']['changed_days']],
                         [later['prior'][3],later['prior'][-1]])
        self.assertEqual(a['day_comparison']['changed_days'][0]['committed_positive'],
                         a['day_comparison']['changed_days'][0]['reread_positive'])
        self.assertEqual(a['day_comparison']['changed_days'][1]['reread_positive'],26*78-1)
        legacy=dict(comm);legacy.pop('by_day')
        self.assertEqual(c.verify(legacy,n,later,new,T+412*M)['day_comparison']['status'],'unavailable')
        _,n,_,_,comm,later,new=fixture()
        bad=copy.deepcopy(comm);bad['by_day'][0]['digest']='0'*64
        with self.assertRaisesRegex(ValueError,'disagree'):c.verify(bad,n,later,new,T+412*M)
