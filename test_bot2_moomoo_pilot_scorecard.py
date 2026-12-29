from copy import deepcopy
from datetime import timedelta
from hashlib import sha256,sha1
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile
import json,unittest

from bot2_moomoo_pilot_scorecard import assess,verify_archive,BRANCH,REPO,PATH,DAY
from bot2_moomoo_stream_pilot import verified_frozen
from bot2_ranked_data_challenger import batches,select_snapshot_pool,stream_plan
from bot2_moomoo_pilot_run import quota_receipt
from bot2_moomoo_readonly import permission_receipt
from bot2_moomoo_stream_review import review_stream
from test_bot2_moomoo_stream_pilot import fixture,perms,quota,snap,O,C,SEC

M=timedelta(minutes=1)
A=O+110*M # actual one-time authorization begins at 11:15 ET

def ms(t):return int(t.timestamp()*1000)

class ScoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw,cls.meta=fixture();cls.plan=verified_frozen(raw,cls.meta)
        first,_=batches(cls.plan)
        selection=select_snapshot_pool(cls.plan,[dict(requested=first,received_at=A.isoformat(),payload=snap(first,A))],A+SEC)
        proposal=stream_plan(cls.plan,selection,300)
        s=A+M;e=s+5*M;frames=[]
        for j in range(1,5):
            t=s+j*M
            for b in proposal['kline']:
                frames.append(dict(received_at=(t+SEC).isoformat(),
                    frame=dict(timestamp=ms(t),type='KLINE',symbol=b['symbol'],
                    data=dict(period='1m',adjust='none',kl_list=[dict(time_ms=ms(t),open_price=10,
                         high_price=10.1,low_price=9.9,close_price=10,volume=100)]))))
        for sym in proposal['order_book']:
            t=e-SEC
            frames.append(dict(received_at=(t+timedelta(milliseconds=100)).isoformat(),
                frame=dict(timestamp=ms(t),type='ORDER_BOOK',symbol=sym,data=dict(exchange='NASDAQ',
                 data_time_ms=ms(t),bid_list=[dict(price=10,volume=10)],ask_list=[dict(price=10.1,volume=10)]))))
        receipts=[review_stream(proposal,[f for f in frames if f['received_at']<(s+i*M).isoformat()],O,C,s,s+i*M) for i in range(1,6)]
        hist=quota_receipt(quota(True),True);sub=quota_receipt(quota())
        cls.good=dict(schema='bot2_moomoo_ranked_stream_pilot_v1',mode='READ_ONLY_DATA_DIAGNOSTIC',
            session=DAY,started_at=A.isoformat(),finished_at=(e+SEC).isoformat(),orders_submitted=0,
            admitted_for_execution=False,frozen_artifact=cls.meta['artifact_id'],frozen_archive_sha256=cls.meta['archive_sha256'],
            **{k:cls.plan[k] for k in ('snapshot_id','ranked_sha256','eligible_sha256')},
            rest_max=7,rest_attempted=6,rest_successful=6,status='completed_diagnostic_only',
            permissions=permission_receipt(perms()),subscription_before=sub,subscription_after=sub,
            history_before=hist,history_after=hist,quota_release_verified=True,
            selection={k:v for k,v in selection.items() if k!='selected'},
            subscription_proposal={k:v for k,v in proposal.items() if k not in ('kline','order_book')},
            stream=dict(status='completed_diagnostic_only',allocated_planned=60,auth_confirmed=True,
                subscription_confirmed=True,cleanup_ack=True,connection_closed=True,window_minutes=5,
                frames_received=len(frames),warmup_frames=0,observed_wire_bytes=10000,observation_start=s.isoformat(),observation_end=e.isoformat(),
                receipt=receipts[-1],minute_boundary_receipts=receipts))

    def go(self,obj):return assess(obj,self.plan,self.meta)

    def test_structural_censoring_not_false_failure(self):
        r=self.go(self.good);b=r['primary_window']['labels']['close_label']
        self.assertEqual((b['expected'],b['structurally_right_censored'],b['observed_post_close'],
                          b['eligible_missing_or_unfinalized']),(150,30,120,0))
        self.assertEqual(r['windows'][0]['labels']['close_label']['eligible_fraction'],None)
        self.assertTrue(r['any_label_candidate_cohort_99pct']);self.assertTrue(r['meets_venue_context_target'])
        self.assertFalse(r['live_data_validated']);self.assertFalse(r['scaling_or_retry_authorized'])

    def test_no_last_minute_lookahead_or_inconsistent_count(self):
        x=deepcopy(self.good);b=x['stream']['receipt']['labels']['close_label']
        b['post_hypothetical_close_updates']=150;b['missing_or_unfinalized']=0
        with self.assertRaises(ValueError):self.go(x)

    def test_cleanup_and_no_duplicate_retry(self):
        for k,v in [('quota_release_verified',False),('subscription_after',quota_receipt(quota(used=60))),
                    ('rest_attempted',8),('rest_successful',5),('orders_submitted',1)]:
            with self.assertRaises(ValueError):self.go({**self.good,k:v})
        r=self.go({**self.good,'status':'quota_reconciliation_required'})
        self.assertTrue(r['requires_new_authorization_for_retry']);self.assertFalse(r['live_data_validated'])

    def test_frozen_lineage_and_membership_limit(self):
        with self.assertRaises(ValueError):self.go({**self.good,'eligible_sha256':'0'*64})
        self.assertFalse(self.go(self.good)['selected_symbol_membership_independently_reconstructed'])
        x=deepcopy(self.good);x['subscription_proposal']['allocated']=61
        with self.assertRaises(ValueError):self.go(x)

    def test_no_stale_or_unknown_bbo_shortcuts(self):
        x=deepcopy(self.good);x['selection']['selected_snapshot_age_counts']['5']=251
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['stream']['receipt']['independently_timed_national_bbo']=30
        with self.assertRaises(ValueError):self.go(x)


    def test_reserve_batch_bounds_and_stale_age_partition(self):
        x=deepcopy(self.good);x['selection']['selected_from_reserve']=1
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['selection']['need_reserve']=True
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['selection']['selected_snapshot_age_counts']['5']=0
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['rest_attempted']=x['rest_successful']=7
        with self.assertRaises(ValueError):self.go(x) # reserve still unrequested
        first,reserve=batches(self.plan)
        selection=select_snapshot_pool(self.plan,[
            dict(requested=first,received_at=A.isoformat(),payload=snap(first,A,maximum=240)),
            dict(requested=reserve,received_at=(A+SEC).isoformat(),payload=snap(reserve,A+SEC,maximum=10))],A+2*SEC)
        x['selection']={k:v for k,v in selection.items() if k!='selected'}
        proposal=stream_plan(self.plan,selection,300)
        x['subscription_proposal']={k:v for k,v in proposal.items() if k not in ('kline','order_book')}
        # Already existing stream aggregate reports counts only, not symbols.
        r=self.go(x);self.assertEqual(r['snapshot_batches'],2);self.assertEqual(r['selected_from_reserve'],10)
        x['selection']['selected_from_reserve']=0
        with self.assertRaises(ValueError):self.go(x)

    def test_unknown_selection_status_and_premature_batches_fail_closed(self):
        x=deepcopy(self.good)
        c=x['selection']['snapshot_status_counts'];c['impossible_status']=c.pop('unrequested')
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['selection']['version']='wrong'
        with self.assertRaises(ValueError):self.go(x)


    def test_impossible_frame_counts_and_wire_bytes(self):
        x=deepcopy(self.good);x['stream']['frames_received']=0
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['stream']['observed_wire_bytes']=1
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['stream']['warmup_frames']=100001
        with self.assertRaises(ValueError):self.go(x)
        x=deepcopy(self.good);x['stream']['receipt']['frame_counts']['outside_observation_window']=1
        with self.assertRaises(ValueError):self.go(x)

    def test_zip_provenance_rejects_mismatch(self):
        buf=BytesIO()
        with ZipFile(buf,'w') as z:z.writestr('summary.json',json.dumps(self.good))
        raw=buf.getvalue();h='a'*40;rid=500
        repo={'full_name':REPO,'id':2}
        run=dict(id=rid,head_sha=h,path=PATH,head_branch=BRANCH,event='workflow_dispatch',run_attempt=1,
            status='completed',conclusion='success',actor={'login':'sjar1'},repository=repo,head_repository=repo,
            created_at=(A-SEC).isoformat(),run_started_at=A.isoformat(),updated_at=(A+10*M).isoformat())
        artifact=dict(id=12,name='bot2-moomoo-stream-pilot-'+str(rid),expired=False,size_in_bytes=len(raw),
            digest='sha256:'+sha256(raw).hexdigest(),created_at=(A+7*M).isoformat(),
            workflow_run=dict(id=rid,head_branch=BRANCH,head_sha=h,repository_id=2,head_repository_id=2))
        file='pin synthetic';b=file.encode();blob=sha1(('blob '+str(len(b))+'\0').encode()+b).hexdigest()
        workflow=dict(content=file,ref=h,sha=blob)
        steps=['Gate one and only one authorized December 29 regular-session dispatch',
            'Verify immutable isolated stream pilot sources',
            'Verify pre-open frozen universe from the exact trusted expanded workflow',
            'Prepare exact WebSocket dependency and run credential-free tests',
            'One five-minute quote-only streaming diagnostic','Preserve aggregate diagnostics only']
        job=dict(id=10,run_id=rid,status='completed',conclusion='success',steps=[dict(name=k,conclusion='success') for k in steps])
        with patch('bot2_moomoo_pilot_scorecard.BLOB',blob),patch('bot2_moomoo_pilot_scorecard.PIN','synthetic'):
            self.assertEqual(verify_archive(raw,artifact,run,workflow,job),self.good)
            for altered in ({**artifact,'digest':'sha256:'+'0'*64},{**artifact,'name':'wrong'}):
                with self.assertRaises(ValueError):verify_archive(raw,altered,run,workflow,job)
            with self.assertRaises(ValueError):verify_archive(raw,artifact,{**run,'run_attempt':2},workflow,job)
            with self.assertRaises(ValueError):verify_archive(raw,artifact,run,workflow,{**job,'steps':[]})
            with self.assertRaises(ValueError):verify_archive(raw,artifact,run,workflow,{**job,'steps':job['steps'][1:]})
            with self.assertRaises(ValueError):verify_archive(raw,artifact,{**run,'created_at':O.isoformat()},workflow,job)
            with self.assertRaises(ValueError):verify_archive(raw,artifact,{**run,'run_started_at':(A+SEC).isoformat()},workflow,job)

if __name__=='__main__':unittest.main()
