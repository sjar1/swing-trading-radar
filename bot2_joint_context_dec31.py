"""One-time Dec31 owner-authorized data-only pilot entrypoint.
Run metadata and pre-open ZIP are checked before any credential is accessed.
No data retained except aggregate summary; no orders, subscription or retry.
"""
import argparse,hashlib,json,os,re,signal,time,zipfile
from pathlib import Path
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_joint_context_pilot import plan
from bot2_joint_context_runner import collect,utcnow,MAX_WALL
from bot2_joint_context_transport import JointMoomoo,JointAlpaca
from bot2_data_confidence import timestamp

DAY='2026-12-31'
NY=ZoneInfo('America/New_York')
OPEN=datetime.fromisoformat(DAY+'T09:30:00-05:00')
DECISION=datetime.fromisoformat(DAY+'T13:20:00-05:00')
DISPATCH_OPEN=datetime.fromisoformat(DAY+'T12:40:00-05:00')
DISPATCH_CLOSE=datetime.fromisoformat(DAY+'T12:58:00-05:00')  # exclusive
PREFLIGHT_CLOSE=DECISION-timedelta(minutes=15,seconds=25)
PRIOR=['2026-12-'+str(x).zfill(2) for x in (9,10,11,14,15,16,17,18,21,22,23,28,29,30)]
FROZEN_NAME='bot2-frozen-2026-12-31-be1c39be6b8fdf8495960f451c74cd8d1a407e98'
EXPANDED_BLOB='42827fe4852bb78f3c6b70f9c0c103af93a284b1'
REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
WORKFLOW='.github/workflows/bot2-moomoo-quote-pilot.yml'

def guard(runs,run_id):
    if type(run_id) is not int or run_id<=0 or runs.get('total_count')!=1 or len(runs.get('workflow_runs',[]))!=1:
        raise ValueError('one dispatch only')
    r=runs['workflow_runs'][0]
    if (r.get('id')!=run_id or r.get('run_attempt')!=1 or r.get('event')!='workflow_dispatch'
        or r.get('head_branch')!=BRANCH or r.get('actor',{}).get('login')!='sjar1'
        or r.get('workflow_id')!=472083618 or r.get('path')!=WORKFLOW or r.get('head_repository',{}).get('full_name')!=REPO
        or not DISPATCH_OPEN<=timestamp(r['created_at'])<DISPATCH_CLOSE):
        raise ValueError('wrong dispatch provenance')

def checked_frozen(archive,artifact,upstream,workflow,jobs):
    """Metadata files obtained directly from GitHub by independently gated job."""
    p=Path(archive);meta=artifact.get('workflow_run',{});digest=artifact.get('digest','')
    pub=timestamp(artifact['created_at'])
    if (artifact.get('name')!=FROZEN_NAME or artifact.get('expired') is not False
        or type(artifact.get('id')) is not int or not re.fullmatch(r'sha256:[0-9a-f]{64}',digest)
        or pub.astimezone(NY).date().isoformat()!=DAY or pub>=OPEN
        or meta.get('id')!=upstream.get('id') or meta.get('head_branch')!='main'
        or meta.get('head_sha')!=upstream.get('head_sha')
        or upstream.get('workflow_id')!=462557323 or upstream.get('path')!='.github/workflows/bot2-expanded.yml'
        or upstream.get('name')!='Bot 2 expanded research' or upstream.get('head_branch')!='main'
        or upstream.get('head_repository',{}).get('full_name')!=REPO or upstream.get('conclusion')!='success'
        or upstream.get('run_attempt')!=1 or upstream.get('event') not in ('schedule','workflow_run')
        or upstream.get('actor',{}).get('login')!='sjar1'
        or timestamp(upstream['created_at'])>pub or workflow.get('sha')!=EXPANDED_BLOB
        or not 0<p.stat().st_size<=4*1024*1024):
        raise ValueError('untrusted frozen receipt')
    good=[]
    for job in jobs.get('jobs',[]):
        steps=job.get('steps',[])
        prepare=[s for s in steps if s.get('name')=='Check session and prepare before open' and s.get('conclusion')=='success']
        if (job.get('conclusion')=='success' and len(prepare)==1 and any(
            s.get('name')=='Run actions/upload-artifact@v4' and s.get('conclusion')=='success'
            and s.get('number')==prepare[0].get('number',-2)+1 for s in steps)):good.append(job)
    if len(good)!=1:raise ValueError('frozen run did not prepare and publish')
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=digest[7:]:raise ValueError('frozen ZIP digest mismatch')
    with zipfile.ZipFile(p) as z:
        if z.namelist()!=['session.json'] or not 0<z.getinfo('session.json').file_size<=8*1024*1024:
            raise ValueError('unexpected frozen archive')
        snapshot=json.loads(z.read('session.json'))
    spec=plan(snapshot,pub,PRIOR,DECISION)
    if spec['session']!=DAY or timestamp(snapshot['window']['open'])!=OPEN:
        raise ValueError('wrong frozen date')
    return snapshot,pub,dict(frozen_artifact=artifact['id'],frozen_archive_sha256=digest[7:],frozen_run=meta['id'],
       frozen_published=pub.isoformat(),snapshot_id=spec['snapshot_id'],prior_dates=PRIOR)

def _dotenv_gate(env):
    return (env.get('BOT2_MOOMOO_JOINT_DEC31_AUTHORIZED')=='1' and env.get('INTRADAY_PAPER_ORDERS')=='0'
        and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/'+BRANCH
        and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_ACTOR')=='sjar1'
        and env.get('GITHUB_RUN_ATTEMPT')=='1' and env.get('GITHUB_WORKFLOW_REF')==REPO+'/'+WORKFLOW+'@refs/heads/'+BRANCH
        and re.fullmatch(r'[0-9]+',env.get('GITHUB_RUN_ID','')) is not None)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--dir',required=True,type=Path);ap.add_argument('--preflight',action='store_true')
    args=ap.parse_args()
    out=dict(session=DAY,status='runner_gate_blocked',admitted_for_execution=False,orders_submitted=0,subscriptions_created=0,
             historical_raw_retained=False)
    try:
        if not _dotenv_gate(os.environ):raise ValueError('owner/branch gate')
        now=utcnow()
        if now.astimezone(NY).date().isoformat()!=DAY or not DISPATCH_OPEN<=now<=PREFLIGHT_CLOSE:
            raise ValueError('outside one-time window')
        def read(name):return json.loads((args.dir/name).read_text())
        guard(read('pilot-runs.json'),int(os.environ['GITHUB_RUN_ID']))
        f,p,meta=checked_frozen(args.dir/'frozen.zip',read('artifact.json'),read('upstream.json'),read('workflow.json'),read('jobs.json'))
        out.update(meta)
        if args.preflight:
            print(json.dumps(dict(out,status='verified_preflight'),separators=(',',':'),allow_nan=False));return
        # Wait before accessing credentials if job has prepared early.
        target=DECISION-timedelta(minutes=17)
        if utcnow()<target:time.sleep((target-utcnow()).total_seconds())
        if not target<=utcnow()<=PREFLIGHT_CLOSE:
            raise ValueError('missed frozen start')
        appkey=os.environ.pop('MOOMOO_APPKEY_ID')
        pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
        if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise ValueError('invalid quote credential')
        key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
        mm=JointMoomoo(appkey,key,f,p,PRIOR,DECISION,provider_quote_only_verified=True);del appkey,key
        alp=JointAlpaca(os.environ.pop('ALPACA_INTRADAY_API_KEY'),os.environ.pop('ALPACA_INTRADAY_API_SECRET'),
                       f,p,PRIOR,DECISION,provider_data_only_verified=True)
        def timeout(*_):raise TimeoutError('wall limit')
        signal.signal(signal.SIGALRM,timeout);signal.alarm(MAX_WALL)
        try:out=dict(collect(f,p,PRIOR,DECISION,mm,alp),**meta)
        finally:signal.alarm(0)
    except Exception:
        out['reason']='preflight_clock_or_runner_initialization_failed'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))
if __name__=='__main__':main()
