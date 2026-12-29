import copy
import unittest
from hashlib import sha1,sha256
from io import BytesIO
import json
from zipfile import ZipFile
from unittest.mock import patch
import bot2_moomoo_recovery_scorecard as scorecard
from unittest.mock import Mock
import test_bot2_moomoo_recovery_pilot as recovery_fixture
from test_bot2_moomoo_recovery_pilot import Clock,APPKEY,KEY,quota
from bot2_moomoo_recovery_pilot import collect,FROZEN_ARTIFACT,FROZEN_HASH
from bot2_moomoo_recovery_scorecard import assess

class ScorecardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        recovery_fixture.RecoveryTests.setUpClass()
        cls.helper=recovery_fixture.RecoveryTests()
        cls.plan=cls.helper.plan

    def review(self,report):
        report['frozen_artifact']=FROZEN_ARTIFACT
        report['frozen_archive_sha256']=FROZEN_HASH
        return assess(report,self.plan)

    def test_complete_zero_stream_not_live_validation(self):
        for refill in (False,True):
            r,_=self.helper._full_collect(refill=refill)
            score=self.review(r)
            self.assertTrue(score['diagnostic_completed'])
            self.assertTrue(score['cleanup_confirmed'])
            self.assertFalse(score['live_data_validated'])
            self.assertFalse(score['retry_allowed'])
            for v in score['actual_window']['labels'].values():
                self.assertEqual(v['actually_eligible'],150)
                self.assertEqual(v['eligible_missing'],150)
                self.assertEqual(v['post_close_candidates'],0)

    def test_quota_block(self):
        r=Mock();r.read.return_value=quota(used=60)
        clock=Clock()
        out=collect(r,APPKEY,KEY,self.plan,self.helper.meta,clock=clock,monotonic=clock.mono)
        score=self.review(out)
        self.assertEqual(score['status'],'previous_quota_not_restored')
        self.assertEqual(score['rest_attempted'],1)
        self.assertFalse(score['previous_quota_restored'])

    def test_cleanup_failure_not_complete(self):
        for used,ack in ((34,True),(0,False)):
            out,_=self.helper._full_collect(after_used=used,cleanup_ack=ack)
            score=self.review(out)
            self.assertFalse(score['cleanup_confirmed'])
            self.assertNotIn('diagnostic_completed',score)

    def test_reference_failure_does_not_erase_observation(self):
        r,_=self.helper._full_collect(ref_error=True)
        score=self.review(r)
        self.assertTrue(score['complete_window'])
        self.assertTrue(score['cleanup_confirmed'])
        self.assertNotIn('benchmark_stability',score)

    def test_partial_transport_does_not_invent_minutes(self):
        from test_bot2_moomoo_recovery_pilot import OpenFakeSocket
        from bot2_moomoo_recovery_pilot import observe
        from datetime import timedelta
        from test_bot2_moomoo_recovery_pilot import SEC
        from test_bot2_moomoo_stream_pilot import perms,snap
        from bot2_ranked_data_challenger import batches
        clock=Clock(step=0.001)
        a,b=batches(self.plan)
        class R:
            def read(_,name):
                if name in ('subscription_quota','after_subscription'):return quota()
                if name=='permissions':return perms()
                if name in ('history_quota','after_history'):return quota(True)
                if name=='snapshot_0':return snap(a,clock.t)
                raise AssertionError(name)
        class Broken(OpenFakeSocket):
            def recv(self,timeout):
                if self.pending:return super().recv(timeout)
                clock.t+=SEC
                raise OSError('synthetic loss')
        def observer(*args,**kw):
            return observe(*args,open_socket=lambda:Broken(clock),**kw)
        r=collect(R(),APPKEY,KEY,self.plan,self.helper.meta,clock=clock,monotonic=clock.mono,
                  sleep=lambda seconds:setattr(clock,'t',clock.t+timedelta(seconds=seconds)),observer=observer)
        score=self.review(r)
        self.assertFalse(score['complete_window'])
        self.assertEqual(score['reached_boundaries'],0)
        for v in score['actual_window']['labels'].values():
            self.assertEqual(v['actually_eligible'],0)
            self.assertEqual(v['not_yet_observed_or_structural'],150)

    def test_archive_authentication_and_member_scope(self):
        r,_=self.helper._full_collect()
        raw=BytesIO()
        with ZipFile(raw,'w') as z:z.writestr('summary.json',json.dumps(r))
        data=raw.getvalue()
        repo=dict(id=123,full_name=scorecard.REPO)
        run=dict(id=scorecard.RUN,head_sha=scorecard.HEAD,path=scorecard.PATH,
                 head_branch=scorecard.BRANCH,event='workflow_dispatch',actor={'login':'sjar1'},
                 run_attempt=1,repository=repo,head_repository=repo,status='completed',
                 conclusion='success',created_at=r['started_at'],run_started_at=r['started_at'],
                 updated_at=r['finished_at'])
        a=dict(id=99,name=f'bot2-moomoo-recovery-pilot-{scorecard.RUN}',expired=False,
               size_in_bytes=len(data),digest='sha256:'+sha256(data).hexdigest(),
               created_at=r['finished_at'],workflow_run=dict(id=scorecard.RUN,
               head_branch=scorecard.BRANCH,head_sha=scorecard.HEAD,repository_id=123,head_repository_id=123))
        body=scorecard.PIN.encode();blob=sha1(f'blob {len(body)}\0'.encode()+body).hexdigest()
        w=dict(content=body.decode(),sha=blob,ref=scorecard.HEAD)
        job=dict(run_id=scorecard.RUN,status='completed',conclusion='success',steps=[
             dict(name=n,conclusion='success') for n in (
             'Gate exactly one separately authorized Dec29 recovery after original pilot',
             'Verify immutable isolated recovery pilot sources','Verify pre-open frozen universe from the exact trusted expanded workflow',
             'Prepare exact WebSocket dependency and run credential-free recovery tests',
             'One 34-unit quota-gated streaming recovery and benchmark stability diagnostic','Preserve aggregate diagnostics only')])
        with patch.object(scorecard,'BLOB',blob):
            self.assertEqual(scorecard.verify_archive(data,a,run,w,job),r)
            with self.assertRaises(ValueError):scorecard.verify_archive(data+b'x',a,run,w,job)
            bad=copy.deepcopy(job);bad['steps'][0]['conclusion']='skipped'
            with self.assertRaises(ValueError):scorecard.verify_archive(data,a,run,w,bad)
            raw=BytesIO()
            with ZipFile(raw,'w') as z:
                z.writestr('summary.json',json.dumps(r));z.writestr('raw_frames.json','[]')
            y=raw.getvalue();a.update(size_in_bytes=len(y),digest='sha256:'+sha256(y).hexdigest())
            with self.assertRaises(ValueError):scorecard.verify_archive(y,a,run,w,job)

    def test_tampered_receipts_rejected(self):
        r,_=self.helper._full_collect()
        for field,val in [('rest_attempted',16),('orders_submitted',1),('previous_run',0),('status','completed_recovery_diagnostic_only')]:
            x=copy.deepcopy(r);x[field]=val
            if field=='status':x['stream']['cleanup_ack']=False
            with self.assertRaises(ValueError):self.review(x)
        x=copy.deepcopy(r);x['stream']['receipt']['actual_receipt']['labels']['open_label']['candidate_post_close']=151
        with self.assertRaises(ValueError):self.review(x)
        x=copy.deepcopy(r);x['selection']['selected_snapshot_age_counts']['5']=251
        with self.assertRaises(ValueError):self.review(x)
        x=copy.deepcopy(r);x['benchmark_stability']['pairs']['open_label__open_label']['total']['expected']=999
        with self.assertRaises(ValueError):self.review(x)

if __name__=='__main__':unittest.main()
