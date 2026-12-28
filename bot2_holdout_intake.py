"""Offline authenticated ZIP admission for the fixed 24-arm prospective review.

Caller supplies independently fetched GitHub metadata, immutable workflow at
run head, exact collect-job log evidence and local ZIP bytes. This module
verifies their relationship and digest; does not contact GitHub, alter the
manifest, select winners, trigger trading or count partial/no-trade as profit.
"""
import argparse
from datetime import datetime,time,timedelta,date
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile
from bot2_profit_robustness import prospective_review,stamp,NY
from bot2_expanded_close import audit

REPO='sjar1/swing-trading-radar'
WORKFLOW_ID=462557323
MAX_ARCHIVE=20_000_000
MAX_JSON=20_000_000
HEX=re.compile(r'[0-9a-f]{40}')


def unique_object(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError('Duplicate JSON key')
        result[k]=v
    return result


def invalid_constant(c):raise ValueError('Nonfinite JSON constant')


def load_closed_zip(raw,day):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_ARCHIVE:raise ValueError('Invalid archive size')
    expected=day+'-iex-closed.json'
    with ZipFile(BytesIO(raw)) as z:
        items=z.infolist()
        if len(items)!=1 or items[0].filename!=expected or not 0<items[0].file_size<=MAX_JSON or items[0].flag_bits&1:
            raise ValueError('Wrong or unsafe closed ZIP member')
        with z.open(items[0]) as f:data=f.read(MAX_JSON+1)
        if len(data)!=items[0].file_size:raise ValueError('Unexpected JSON size')
        obj=json.loads(data,object_pairs_hook=unique_object,parse_constant=invalid_constant)
    return obj


def admit(day,manifest,raw,artifact,run,workflow,job,log):
    """Return a verified item consumed by the existing prospective_review.

    `workflow` is fetched file evidence including content, sha, verified ref
    (the immutable run head); job/log supplied from that run's collect job.
    Run retries lack artifact-attempt identity in standard artifact metadata;
    conservatively mark unavailable rather than admit a possibly stale ZIP.
    """
    if day not in manifest['regular_evaluation_sessions'] or day in manifest['shortened_sessions_report_separately']:
        raise ValueError('Outside registered regular session dates')
    pin=manifest['checkout_revision'];path=manifest['workflow_path'];name='bot2-closed-'+day+'-'+manifest['artifact_name_suffix']
    if not HEX.fullmatch(pin) or path!='.github/workflows/bot2-expanded.yml':raise ValueError('Wrong protocol source')
    if (run.get('workflow_id')!=WORKFLOW_ID or run.get('path')!=path or run.get('head_branch')!='main'
            or run.get('status')!='completed' or run.get('conclusion')!='success' or run.get('run_attempt')!=1
            or run.get('repository',{}).get('full_name')!=REPO or run.get('head_repository',{}).get('full_name')!=REPO
            or not HEX.fullmatch(run.get('head_sha','')) or type(run.get('id')) is not int or run['id']<=0):
        raise ValueError('Invalid trusted run or ambiguous rerun attempt')
    rid=run['id'];meta=artifact.get('workflow_run',{});aid=artifact.get('id')
    if (artifact.get('name')!=name or artifact.get('expired') is not False or type(aid) is not int or aid<=0
            or meta.get('id')!=rid or meta.get('head_branch')!='main' or meta.get('head_sha')!=run['head_sha']
            or meta.get('repository_id')!=run['repository']['id'] or meta.get('head_repository_id')!=run['head_repository']['id']
            or artifact.get('size_in_bytes')!=len(raw) or artifact.get('digest')!='sha256:'+sha256(raw).hexdigest()):
        raise ValueError('Artifact identity/digest/size mismatch')
    created=stamp(artifact['created_at']);start=stamp(run['run_started_at']);end=stamp(run['updated_at'])
    close=datetime.combine(date.fromisoformat(day),time(16,0),NY)
    # Artifact publication must be after full close and during this exact run.
    # Later rerenders or unrelated historical artifacts are not silently admitted.
    if not close<=created<=end or not start<=created or created.astimezone(NY).date().isoformat()!=day:
        raise ValueError('Wrong closed artifact publication time')
    body=workflow.get('content','')
    # Validate immutable ref, exact returned Git blob digest, unique checkout pin.
    # Git SHA-1 here is object identity, not the ZIP integrity mechanism.
    from hashlib import sha1
    enc=body.encode('utf-8');blob=sha1(('blob '+str(len(enc))+'\0').encode()+enc).hexdigest()
    refs=re.findall(r'^\s*ref:\s*([0-9a-f]{40})\s*$',body,re.M)
    if workflow.get('ref')!=run['head_sha'] or workflow.get('sha')!=blob or refs!=[pin]:
        raise ValueError('Immutable workflow pin or blob mismatch')
    if (job.get('run_id')!=rid or job.get('name')!='collect' or job.get('status')!='completed' or job.get('conclusion')!='success'
            or type(job.get('id')) is not int or job['id']<=0):raise ValueError('Invalid collect job')
    steps=job.get('steps',[])
    if not all(any(s.get('name')==k and s.get('conclusion')=='success' for s in steps) for k in (
            'Run actions/checkout@v4','Replay completed IEX bars','Run actions/upload-artifact@v4')):
        raise ValueError('Missing successful collect step')
    # Log must confirm actual checkout and exact artifact upload; path alone is
    # not enough. Lines from trusted job logs can be redacted to these receipts.
    if (not re.search(r'git checkout --progress --force '+pin+r'(?:\s|$)',log)
            or not re.search(r'Artifact '+re.escape(name)+r'(?:\.zip)? (?:has been successfully uploaded!.*|successfully finalized\. )Artifact ID '+str(aid)+r'(?:\s|$)',log)):
        raise ValueError('Missing actual pinned checkout or artifact upload log')
    report=load_closed_zip(raw,day)
    t=stamp(report['through']).astimezone(NY)
    if (report.get('session')!=day or report.get('feed')!='iex' or report.get('policy','original')!='original'
            or report.get('status')!='closed' or report.get('mode')!='PAPER_DRY_RUN' or type(report.get('orders_submitted')) is not int
            or report['orders_submitted']!=0 or t!=close-timedelta(minutes=1)
            or stamp(report['frozen_at'])>=datetime.combine(date.fromisoformat(day),time(9,30),NY)):
        raise ValueError('Wrong original closed report or non-prior snapshot')
    audit(report)
    return dict(report=report,provenance=dict(checkout_revision=pin,workflow_path=path,head_branch='main',
                artifact_name=name,head_sha=run['head_sha'],run_id=rid,artifact_id=aid,job_id=job['id'],
                artifact_digest=artifact['digest'],published=artifact['created_at'],immutable_workflow_blob=blob))


def batch(items,manifest):
    """Consume all validated days, never substitute a new date or best result."""
    return prospective_review(items,manifest)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('day');p.add_argument('archive',type=Path);p.add_argument('evidence',type=Path);p.add_argument('--manifest',type=Path,default=Path('bot2_profit_holdout_v1.json'))
    a=p.parse_args();e=json.loads(a.evidence.read_text());m=json.loads(a.manifest.read_text());item=admit(a.day,m,a.archive.read_bytes(),e['artifact'],e['run'],e['workflow'],e['job'],e['log']);r=batch([item],m)
    print(json.dumps(dict(provenance=item['provenance'],result=r),indent=2,allow_nan=False))
