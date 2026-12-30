import copy,hashlib,io,json,tempfile,unittest,zipfile
from datetime import timedelta
from unittest.mock import patch
import bot2_joint_context_dec31_review as review
import test_bot2_joint_context_dec31 as prereq
import test_bot2_joint_context_runner as fixtures
from bot2_joint_context_dec31 import checked_frozen,PRIOR,DECISION,DISPATCH_OPEN,DISPATCH_CLOSE
from bot2_ranked_data_challenger import freeze
from bot2_joint_context_runner import collect

M=timedelta(minutes=1);S=timedelta(seconds=1)
class Audit(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        f=prereq.Preflight();self.frozen=f.archive(self.tmp.name,f.setup_snapshot())
        snap,pub,meta=checked_frozen(*self.frozen);d=DECISION
        with patch.object(fixtures,'D',d),patch.object(fixtures,'O',review.ts(snap['window']['open'])):
            clock=fixtures.Clock(d-17*M);plan=freeze(snap,pub,PRIOR)
            self.r=collect(snap,pub,PRIOR,d,fixtures.Fake(clock,plan,'moomoo'),fixtures.Fake(clock,plan,'alp'),
                           clock=clock,sleep=clock.sleep,run_wave=fixtures.serial_wave)
        self.r.update(meta);self.assertEqual(self.r['status'],'completed_diagnostic_only')
        rid=123;aid=321;head='b'*40;repo={'full_name':review.REPO,'id':42}
        self.run=dict(id=rid,run_attempt=1,event='workflow_dispatch',head_branch=review.BRANCH,actor={'login':'sjar1'},
          workflow_id=472083618,path=review.WORKFLOW,head_repository=repo,repository=repo,
          created_at=DISPATCH_OPEN.isoformat(),run_started_at=DISPATCH_OPEN.isoformat(),head_sha=head,
          status='completed',conclusion='success',updated_at=(d+23*M).isoformat())
        self.runs={'total_count':1,'workflow_runs':[self.run]};self.name=f'bot2-moomoo-joint-context-dec31-{rid}'
        self.artifact=dict(id=aid,name=self.name,expired=False,created_at=(d+22*M).isoformat(),
          workflow_run=dict(id=rid,head_branch=review.BRANCH,head_sha=head,repository_id=42,head_repository_id=42))
        body='ref: '+review.PIN+'\n';self.blob=hashlib.sha1(('blob '+str(len(body))+'\0'+body).encode()).hexdigest()
        self.workflow=dict(ref=head,sha=self.blob,content=body)
        self.job=dict(run_id=rid,name='pilot',status='completed',conclusion='success',started_at=self.run['run_started_at'],
          completed_at=(d+23*M).isoformat(),steps=[dict(name=s,conclusion='success') for s in review.STEPS])
        self.log=f'git checkout --progress --force {review.PIN}\nArtifact {self.name} successfully finalized. Artifact ID {aid}\n'
    def intake(self,*,corrupt_digest=False):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:z.writestr('summary.json',json.dumps(self.r))
        raw=b.getvalue();a=dict(self.artifact,size_in_bytes=len(raw),digest='sha256:'+('0'*64 if corrupt_digest else hashlib.sha256(raw).hexdigest()))
        with patch.object(review,'BLOB',self.blob):return review.admit(raw,a,self.runs,self.workflow,self.job,self.log,self.frozen)
    def test_exact_admission(self):
        r=self.intake();self.assertEqual(r['artifact_id'],321);self.assertFalse(r['trading_ready']);self.assertTrue(any(r['identified_direction_pass_slots_by_threshold'].values()))
    def test_last_allowed_dispatch(self):
        self.run['created_at']=(DISPATCH_CLOSE-S).isoformat();self.run['run_started_at']=self.run['created_at'];self.job['started_at']=self.run['created_at'];self.assertEqual(self.intake()['session'],review.DAY)
    def test_exclusive_close(self):
        self.run['created_at']=DISPATCH_CLOSE.isoformat()
        with self.assertRaises(ValueError):self.intake()
    def test_duplicate_dispatch(self):
        self.runs['total_count']=2
        with self.assertRaises(ValueError):self.intake()
    def test_old_artifact_name(self):
        self.artifact['name']=self.name.replace('dec31','dec30')
        with self.assertRaises(ValueError):self.intake()
    def test_old_workflow_step(self):
        self.job['steps'][3]['name']='Recheck single dispatch before data access'
        with self.assertRaises(ValueError):self.intake()
    def test_digest(self):
        with self.assertRaises(ValueError):self.intake(corrupt_digest=True)
    def test_gate_blocked_not_a_success(self):
        self.r={k:self.r[k] for k in ('session','admitted_for_execution','historical_raw_retained','orders_submitted','subscriptions_created')};self.r['status']='runner_gate_blocked'
        self.assertEqual(self.intake()['status'],'unavailable')
    def test_exceed_budget(self):
        self.r['request_counts']['alpaca']=29
        with self.assertRaises(ValueError):self.intake()
    def test_old_workflow_hash(self):
        self.workflow['sha']='31d391f04ab320238ff3c8cbdc5863b224e43ff2'
        with self.assertRaises(ValueError):self.intake()
    def test_coverage_without_directional_pass_is_not_promising(self):
        # Test the wrapper's reporting distinction independently of the
        # existing summary arithmetic validator (which is separately tested).
        from bot2_peer_breadth import CELLS
        risk={str(t):dict.fromkeys(CELLS,0) for t in (50,60,65)}
        for v in risk.values():v['ref_unknown_proxy_unknown']=500
        result=dict(status='aggregate_consistent_diagnostic_only',classification='one_window_promising_not_repeatable',
                    primary={'universe':{'risk':risk}})
        with patch.object(review,'summary_review',return_value=result):
            r=self.intake();self.assertEqual(r['classification'],'coverage_only_no_directional_pass')
            self.assertFalse(r['trading_ready'])
    def test_no_log(self):
        self.log=''
        with self.assertRaises(ValueError):self.intake()
