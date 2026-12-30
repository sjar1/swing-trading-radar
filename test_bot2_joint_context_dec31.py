import copy,hashlib,json,tempfile,unittest,zipfile,io
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path
from bot2_joint_context_dec31 import *
from bot2_joint_context_dec31 import _dotenv_gate
from test_bot2_ranked_data_challenger import snapshot

class Preflight(unittest.TestCase):
    def setup_snapshot(self):
        s=snapshot();s['window']={k:v.replace('2026-12-28',DAY) for k,v in s['window'].items()}
        s['prior']=[d+'T09:30:00-05:00' for d in PRIOR]
        s['frozen_at']=DAY+'T06:03:00-05:00'
        return s
    def archive(self,tmp,s):
        p=Path(tmp)/'frozen.zip'
        with zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('session.json',json.dumps(s))
        artifact=dict(id=1,name=FROZEN_NAME,expired=False,
            digest='sha256:'+hashlib.sha256(p.read_bytes()).hexdigest(),created_at=DAY+'T11:04:00Z',
            workflow_run=dict(id=2,head_branch='main',head_sha='a'*40))
        upstream=dict(id=2,workflow_id=462557323,path='.github/workflows/bot2-expanded.yml',
            name='Bot 2 expanded research',head_branch='main',head_sha='a'*40,head_repository={'full_name':REPO},
            conclusion='success',run_attempt=1,event='workflow_run',actor={'login':'sjar1'},created_at=DAY+'T11:02:00Z')
        jobs=dict(jobs=[dict(conclusion='success',steps=[
          dict(name='Check session and prepare before open',conclusion='success',number=8),
          dict(name='Run actions/upload-artifact@v4',conclusion='success',number=9),
          dict(name='Run actions/upload-artifact@v4',conclusion='skipped',number=17)])])
        return [p,artifact,upstream,{'sha':EXPANDED_BLOB},jobs]
    def test_exact_preopen_archive(self):
        with tempfile.TemporaryDirectory() as t:
            args=self.archive(t,self.setup_snapshot());s,p,meta=checked_frozen(*args)
            self.assertEqual(s['window']['date'],DAY);self.assertEqual(meta['prior_dates'],PRIOR)
    def test_digest_old_prior_and_wrong_upstream_fail_closed(self):
        for mode in ('digest','prior','upstream','postopen','step'):
            with tempfile.TemporaryDirectory() as t:
                s=self.setup_snapshot()
                if mode=='prior':s['prior'][0]='2026-12-08T09:30:00-05:00'
                a=self.archive(t,s)
                if mode=='digest':a[1]['digest']='sha256:'+'0'*64
                if mode=='upstream':a[2]['workflow_id']=9
                if mode=='postopen':a[1]['created_at']=DAY+'T14:31:00Z'
                if mode=='step':a[4]['jobs'][0]['steps'][1]['conclusion']='skipped'
                with self.assertRaises(ValueError):checked_frozen(*a)
    def test_single_dispatch(self):
        r=dict(id=123,run_attempt=1,event='workflow_dispatch',head_branch=BRANCH,actor={'login':'sjar1'},
          workflow_id=472083618,path=WORKFLOW,head_repository={'full_name':REPO},created_at=DAY+'T17:45:00Z')
        a={'total_count':1,'workflow_runs':[r]};guard(a,123)
        for k,v in [('run_attempt',2),('head_branch','main'),('event','schedule'),('id',124),('created_at',DAY+'T17:39:59Z'),('created_at',DAY+'T17:58:00Z'),('created_at','2026-12-30T17:45:00Z')]:
            z=copy.deepcopy(a);z['workflow_runs'][0][k]=v
            with self.assertRaises(ValueError):guard(z,123)
        for created_at in (DAY+'T17:40:00Z',DAY+'T17:57:59Z'):
            z=copy.deepcopy(a);z['workflow_runs'][0]['created_at']=created_at;guard(z,123)
        z=copy.deepcopy(a);z['total_count']=2;z['workflow_runs'].append(r)
        with self.assertRaises(ValueError):guard(z,123)
    def test_exact_regular_prior_and_no_early_close(self):
        self.assertEqual(PRIOR,['2026-12-'+str(x).zfill(2) for x in (9,10,11,14,15,16,17,18,21,22,23,28,29,30)])
        self.assertEqual((DISPATCH_CLOSE-DISPATCH_OPEN).total_seconds(),1080)
        self.assertEqual(DECISION-DISPATCH_CLOSE,timedelta(minutes=22))
    def test_no_credentials_without_owner_branch(self):
        e=dict(BOT2_MOOMOO_JOINT_DEC31_AUTHORIZED='1',INTRADAY_PAPER_ORDERS='0',GITHUB_REPOSITORY=REPO,
              GITHUB_REF='refs/heads/'+BRANCH,GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_ACTOR='sjar1',
              GITHUB_RUN_ATTEMPT='1',GITHUB_WORKFLOW_REF=REPO+'/'+WORKFLOW+'@refs/heads/'+BRANCH,GITHUB_RUN_ID='123')
        self.assertTrue(_dotenv_gate(e));e['GITHUB_REF']='refs/heads/main';self.assertFalse(_dotenv_gate(e))
    def test_late_or_early_run_never_constructs_transports(self):
        e=dict(BOT2_MOOMOO_JOINT_DEC31_AUTHORIZED='1',INTRADAY_PAPER_ORDERS='0',GITHUB_REPOSITORY=REPO,
              GITHUB_REF='refs/heads/'+BRANCH,GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_ACTOR='sjar1',
              GITHUB_RUN_ATTEMPT='1',GITHUB_WORKFLOW_REF=REPO+'/'+WORKFLOW+'@refs/heads/'+BRANCH,GITHUB_RUN_ID='123')
        for now in (DISPATCH_OPEN-timedelta(seconds=1),PREFLIGHT_CLOSE+timedelta(seconds=1)):
            with patch.dict(os.environ,e,clear=True), patch('sys.argv',['pilot','--dir','/missing']), patch('bot2_joint_context_dec31.utcnow',return_value=now), patch('bot2_joint_context_dec31.JointMoomoo') as mm, patch('bot2_joint_context_dec31.JointAlpaca') as alp, redirect_stdout(io.StringIO()) as out:
                main()
                result=json.loads(out.getvalue())
                self.assertEqual(result['status'],'runner_gate_blocked')
                self.assertFalse(result['admitted_for_execution'])
                self.assertEqual(result['orders_submitted'],0)
                mm.assert_not_called();alp.assert_not_called()
if __name__=='__main__':unittest.main()
