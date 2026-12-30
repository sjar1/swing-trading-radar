"""Read-only receipt intake for the exact owner-approved Dec31 pilot.

Reuse the Dec30 arithmetic validator, but never its date, workflow pin,
launch window or artifact name. Accept only separately retrieved GitHub
provenance and the new day's frozen receipt; no live calls or deployment.
"""
from hashlib import sha1,sha256
from io import BytesIO
from zipfile import ZipFile
import json,re
from bot2_data_confidence import timestamp as ts
from bot2_holdout_intake import unique_object,invalid_constant
from bot2_joint_context_dec31 import DAY,DECISION,REPO,BRANCH,WORKFLOW,guard,checked_frozen
from bot2_joint_context_receipt_review import summary_review,require

PIN='75ddbd612395d213bc622a76d8744de992f82e70'
BLOB='4477498d8a4cf6c6f19933c3de2733a6a3e3499d'
STEPS=('Gate one Dec31 owner dispatch and locate exact trusted pre-open frozen artifact',
       'Verify immutable data-only source','Run credential-free isolated pilot tests and preflight',
       'Wait for the authorized dispatch window to close; recheck single dispatch before data access',
       'One bounded no-subscription data-quality pilot','Preserve aggregate diagnostics only')
MAX_ZIP=4*1024*1024


def _noncompleted(r,meta):
    require(r['session']==DAY and r['admitted_for_execution'] is False and
            r['historical_raw_retained'] is False and type(r['orders_submitted']) is int and
            r['orders_submitted']==0 and type(r['subscriptions_created']) is int and
            r['subscriptions_created']==0,'unsafe incomplete receipt')
    for k,v in meta.items():
        if k in r:require(r[k]==v,'wrong frozen provenance')
    require(r['status'] in ('runner_gate_blocked','stopped_or_unavailable','outside_predeclared_start_window',
                            'quota_not_clear','quota_unverified'),'unknown incomplete state')
    return dict(status='unavailable',classification=r['status'],admitted_for_execution=False,
                orders_submitted=0,live_coverage_proven=False)


def admit(raw,artifact,runs,workflow,job,log,frozen_bundle):
    """Do not pass a later artifact for a missed/failed earlier dispatch."""
    rid=job.get('run_id');guard(runs,rid);run=runs['workflow_runs'][0]
    require(run['status']=='completed' and run['conclusion']=='success' and run['repository']['full_name']==REPO,
            'untrusted pilot completion')
    body=workflow['content'].encode();blob=sha1(('blob '+str(len(body))+'\0').encode()+body).hexdigest()
    require(workflow['ref']==run['head_sha'] and workflow['sha']==blob==BLOB and
            re.findall(r'^\s*ref:\s*([0-9a-f]{40})\s*$',workflow['content'],re.M)==[PIN],
            'wrong Dec31 immutable workflow')
    aid=artifact['id'];name=f'bot2-moomoo-joint-context-dec31-{rid}';am=artifact['workflow_run']
    require(artifact['name']==name and artifact['expired'] is False and type(aid) is int and aid>0
            and am['id']==rid and am['head_branch']==BRANCH and am['head_sha']==run['head_sha']
            and am['repository_id']==run['repository']['id'] and am['head_repository_id']==run['head_repository']['id']
            and isinstance(raw,bytes) and 0<len(raw)<=MAX_ZIP and artifact['size_in_bytes']==len(raw)
            and artifact['digest']=='sha256:'+sha256(raw).hexdigest(),'pilot artifact identity/digest')
    require(job['name']=='pilot' and job['status']=='completed' and job['conclusion']=='success','wrong pilot job')
    for step in STEPS:
        require(sum(s['name']==step and s['conclusion']=='success' for s in job['steps'])==1,'missing successful pilot step')
    require(re.search(r'git checkout --progress --force '+PIN+r'(?:\s|$)',log) and
            re.search(r'Artifact '+re.escape(name)+r'(?:\.zip)? (?:has been successfully uploaded!.*|successfully finalized\. )Artifact ID '+str(aid)+r'(?:\s|$)',log),'missing actual checkout/upload logs')
    stamp=ts(artifact['created_at'])
    require(ts(run['created_at'])<=ts(run['run_started_at'])<=ts(job['started_at'])<=stamp<=ts(job['completed_at'])<=ts(run['updated_at']),
            'artifact publication chronology')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=MAX_ZIP,'wrong bounded archive')
        r=json.loads(z.read('summary.json'),object_pairs_hook=unique_object,parse_constant=invalid_constant)
    _,_,meta=checked_frozen(*frozen_bundle)
    if r['status']=='completed_diagnostic_only':
        result=summary_review(r,meta,DECISION,DAY)
        require(ts(job['started_at'])<=ts(r['started_at'])<=ts(r['finished_at'])<=stamp,'summary outside job')
        risk=result['primary']['universe']['risk']
        identified={k:sum(v for c,v in cells.items() if c.endswith('_proxy_pass')) for k,cells in risk.items()}
        result['identified_direction_pass_slots_by_threshold']=identified
        result['coverage_only_not_directional_pass']=not any(identified.values())
        if result['classification']=='one_window_promising_not_repeatable' and not any(identified.values()):
            result['classification']='coverage_only_no_directional_pass'
        result.update(trading_ready=False,live_target_ohlcv_recovery_proven=False)
    else:
        result=_noncompleted(r,meta)
    return dict(result,artifact_id=aid,run_id=rid,artifact_sha256=artifact['digest'][7:],orders_submitted=0)
