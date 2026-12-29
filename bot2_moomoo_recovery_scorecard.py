"""Independent aggregate-only review of the separately authorized Dec29 recovery.
No network, raw prices, execution eligibility, retries, or workflow changes.
"""
from collections import Counter
from datetime import timedelta
from hashlib import sha256,sha1
from io import BytesIO
import json
from zipfile import ZipFile
from bot2_data_confidence import timestamp
from bot2_holdout_intake import unique_object,invalid_constant
from bot2_moomoo_readonly import BENCHMARKS, NY
from bot2_ranked_data_challenger import digest, _validate_plan, FRESH, TARGET, VERSION, INITIAL
from bot2_moomoo_recovery_pilot import REST_MAX, ZERO_QUOTA, ORIGINAL_RUN, FROZEN_ARTIFACT, FROZEN_RUN, FROZEN_HASH
from bot2_moomoo_stream_pilot import verified_frozen
from bot2_moomoo_bounded_review import M, TAIL, WIRE_LIMIT, FRAME_LIMIT, MESSAGE_LIMIT
from bot2_moomoo_bar_stability import MODES

RUN=52566542345
HEAD='36f9b925fab574c50218814e5cbe82ff3963435c'
PIN='c579c7d329259290f484946f1e1531ab58c77160'
BLOB='bc1c9e27e3f2b99eecbe2b1693621c8ff544339a'
REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
PATH='.github/workflows/bot2-moomoo-quote-pilot.yml'
MAX_ZIP=256*1024
DAY='2026-12-29'


def _require(flag,msg):
    if not flag:raise ValueError(msg)


def _count(v,lo=0,hi=None):
    return type(v) is int and lo<=v and (hi is None or v<=hi)


def verify_archive(raw,artifact,run,workflow,job):
    """Authenticate independently retrieved archive, run and pinned workflow."""
    _require(run.get('id')==RUN and run.get('head_sha')==HEAD and run.get('path')==PATH
        and run.get('head_branch')==BRANCH and run.get('event')=='workflow_dispatch'
        and run.get('actor',{}).get('login')=='sjar1' and run.get('run_attempt')==1
        and run.get('repository',{}).get('full_name')==REPO
        and run.get('head_repository',{}).get('full_name')==REPO
        and run.get('status')=='completed' and run.get('conclusion')=='success','wrong recovery run')
    ar=artifact.get('workflow_run',{})
    _require(isinstance(raw,bytes) and 0<len(raw)<=MAX_ZIP and artifact.get('name')==f'bot2-moomoo-recovery-pilot-{RUN}'
        and artifact.get('expired') is False and artifact.get('size_in_bytes')==len(raw)
        and artifact.get('digest')=='sha256:'+sha256(raw).hexdigest() and ar.get('id')==RUN
        and ar.get('head_branch')==BRANCH and ar.get('head_sha')==HEAD
        and _count(artifact.get('id'),1) and _count(run.get('repository',{}).get('id'),1)
        and _count(run.get('head_repository',{}).get('id'),1)
        and ar.get('repository_id')==run['repository']['id'] and ar.get('head_repository_id')==run['head_repository']['id'],
        'wrong recovery artifact')
    body=workflow.get('content','').encode()
    _require(workflow.get('ref')==HEAD and workflow.get('sha')==BLOB
        and sha1(f'blob {len(body)}\0'.encode()+body).hexdigest()==BLOB and PIN.encode() in body,
        'wrong recovery workflow pin')
    required=('Gate exactly one separately authorized Dec29 recovery after original pilot',
        'Verify immutable isolated recovery pilot sources','Verify pre-open frozen universe from the exact trusted expanded workflow',
        'Prepare exact WebSocket dependency and run credential-free recovery tests',
        'One 34-unit quota-gated streaming recovery and benchmark stability diagnostic','Preserve aggregate diagnostics only')
    _require(job.get('run_id')==RUN and job.get('status')=='completed' and job.get('conclusion')=='success'
        and all(any(s.get('name')==k and s.get('conclusion')=='success' for s in job.get('steps',[])) for k in required),
        'unverified recovery job')
    d,rs,ap,re=map(timestamp,(run['created_at'],run['run_started_at'],artifact['created_at'],run['updated_at']))
    _require(d<=rs<=ap<=re and all(x.astimezone(NY).date().isoformat()==DAY for x in (d,rs,ap,re)), 'invalid publication chronology')
    with ZipFile(BytesIO(raw)) as z:
        members=z.infolist()
        _require(len(members)==1 and members[0].filename=='summary.json'
            and 0<members[0].file_size<=MAX_ZIP and not members[0].flag_bits&1,'unexpected artifact contents')
        data=z.read(members[0])
    report=json.loads(data,object_pairs_hook=unique_object,parse_constant=invalid_constant)
    _require(isinstance(report,dict),'malformed summary')
    if 'started_at' in report:
        # GitHub's publication time is second-resolution; allow only that precision.
        _require(rs<=timestamp(report['started_at'])<=timestamp(report['finished_at'])<ap+timedelta(seconds=1),'receipt outside run window')
    return report


def _window(x,cutoff,planned,eligible):
    _require(timestamp(x['cutoff'])==cutoff and set(x['labels'])==set(MODES)
        and x.get('bar_finality_verified') is False and x.get('national_bbo')==0
        and x.get('expected_explicit_venue_symbols')==4 and _count(x.get('fresh_explicit_venue_symbols'),0,4),
        'wrong stream window')
    result={}
    for name,y in x['labels'].items():
        post=y.get('candidate_post_close');seen=y.get('observed_eligible_labels')
        bm=y.get('benchmarks',{})
        _require(y.get('planned_slots')==planned and y.get('eligible_completed_windows')==eligible
            and y.get('structural_or_unobserved')==planned-eligible and _count(seen,0,eligible)
            and _count(post,0,seen) and y.get('eligible_missing_or_unfinalized')==eligible-post
            and _count(y.get('invalid_latest'),0,seen-post) and set(bm)==set(BENCHMARKS)
            and all(_count(v,0,eligible//30) for v in bm.values())
            and sum(bm.values())<=post<=sum(bm.values())+26*(eligible//30),'invalid minute partition')
        result[name]=dict(expected=planned,actually_eligible=eligible,not_yet_observed_or_structural=planned-eligible,
            post_close_candidates=post,eligible_missing=eligible-post,cohort_candidates=post-sum(bm.values()),
            cohort_eligible=26*(eligible//30),benchmark_candidates=bm,benchmark_eligible_each=eligible//30)
    return dict(cutoff=cutoff.isoformat(),labels=result,explicit_book_symbols_fresh=x['fresh_explicit_venue_symbols'])


def _stability(r):
    pairs=r.get('pairs',{})
    _require(r.get('status')=='retrospective_diagnostic_only' and r.get('reference_requests_observed')==8
       and set(pairs)=={p+'__'+q for p in MODES for q in MODES}
       and r.get('final_bar_semantics_verified') is False and r.get('live_coverage_restored') is False
       and r.get('admitted_for_execution') is False,'invalid benchmark stability summary')
    for p,x in pairs.items():
        _require(set(x.get('benchmarks',{}))==set(BENCHMARKS),'wrong benchmark reference roster')
        total=Counter()
        for s,v in x['benchmarks'].items():
            _require(v.get('expected')==5 and all(_count(n,0,5) for n in v.values()),'invalid reference count')
            allowed={'expected','reference_stable','reference_changed','reference_missing',
                *{p+'_'+k for p in ('at_close','post_close') for k in ('missing','stable_match','disagree')}}
            _require(set(v)<=allowed and sum(v.get('reference_'+k,0) for k in ('stable','changed','missing'))==5,
                'reference denominator mismatch')
            for mode in ('at_close','post_close'):
                _require(sum(v.get(mode+'_'+k,0) for k in ('missing','stable_match','disagree'))==v.get('reference_stable',0),
                         'candidate comparison denominator mismatch')
            total.update(v)
        _require(dict(total)==x.get('total'),'aggregate reference totals mismatch')
    return pairs


def _snapshot(x,plan,reads):
    """Independent count partitions; no symbol lists or executable quote claim."""
    n=len(plan['eligible']);a=x.get('selected_count');counts=x.get('snapshot_status_counts',{})
    _require(x.get('version')==VERSION and x.get('snapshot_id')==plan['snapshot_id']
        and x.get('prior_eligible')==n and x.get('prior_ineligible')==500-n
        and x.get('target')==TARGET and _count(a,0,TARGET) and x.get('shortfall')==TARGET-a
        and isinstance(counts,dict) and all(_count(v,0,n) for v in counts.values())
        and sum(counts.values())==n and a==min(TARGET,counts.get(FRESH,0))
        and _count(x.get('selected_from_reserve'),0,min(a,max(0,n-INITIAL)))
        and x.get('admitted_for_execution') is False and x.get('independent_bbo')==0,
        'invalid snapshot coverage partition')
    b=x.get('benchmarks',{})
    _require(set(b)==set(BENCHMARKS),'bad snapshot benchmark roster')
    snapshots=[r for r in reads if r['name'].startswith('snapshot_')]
    _require(bool(snapshots) and timestamp(snapshots[-1]['received_at'])<=timestamp(x['cutoff']) and
        timestamp(x['cutoff'])<timestamp(plan['closing']) and
        (len(snapshots)==2 or x['selected_from_reserve']==0),'invalid snapshot timing or refill')
    for k,maximum in (('eligible',counts.get(FRESH,0)),('selected',a),
                      ('benchmark',sum(v==FRESH for v in b.values()))):
        v=x.get(k+'_snapshot_age_counts',{})
        _require(set(v)=={'5','15','30'} and all(_count(i,0,maximum) for i in v.values())
            and v['5']<=v['15']<=v['30']==maximum,'invalid snapshot age denominator')
    return {k:x[k] for k in ('prior_eligible','selected_count','shortfall','selected_from_reserve',
          'snapshot_status_counts','benchmarks','eligible_snapshot_age_counts','selected_snapshot_age_counts',
          'benchmark_snapshot_age_counts','cutoff','independent_bbo')}


def assess(r,plan):
    _validate_plan(plan)
    _require(r.get('schema')=='bot2_moomoo_recovery_stream_pilot_v1'
        and r.get('mode')=='READ_ONLY_DATA_DIAGNOSTIC' and type(r.get('orders_submitted')) is int
        and r['orders_submitted']==0 and r.get('admitted_for_execution') is False,'not read-only recovery receipt')
    result=dict(status=r.get('status'),admitted_for_execution=False,retry_allowed=False,live_data_validated=False)
    if 'started_at' not in r:
        _require(r.get('status') in ('runner_gate_blocked','credential_or_verified_roster_initialization_failed'),
                 'missing execution chronology')
        return result
    _require(r.get('session')==DAY and r.get('previous_run')==int(ORIGINAL_RUN)
        and r.get('previous_cleanup_ack_verified') is False and r.get('frozen_artifact')==FROZEN_ARTIFACT
        and r.get('frozen_archive_sha256')==FROZEN_HASH and all(r.get(k)==plan.get(k) for k in ('snapshot_id','ranked_sha256','eligible_sha256')),
        'incorrect frozen or original-run lineage')
    start,finish=map(timestamp,(r['started_at'],r['finished_at']))
    o,c=map(timestamp,(plan['opening'],plan['closing']))
    _require(o<=start<=finish<=c and r.get('rest_max')==REST_MAX,'wrong regular window or request budget')
    n=r.get('rest_attempted');m=r.get('rest_successful');reads=r.get('rest_receipts')
    _require(_count(n,0,REST_MAX) and _count(m,0,n) and isinstance(reads,list) and len(reads)==m and n-m<=1,
        'REST receipt count mismatch')
    names=[];last=start
    for row in reads:
        s,a=map(timestamp,(row['requested_at'],row['received_at']))
        _require(last<=s<=a<=finish,'invalid actual REST chronology')
        names.append(row['name']);last=a
    normal=['subscription_quota','permissions','history_quota','snapshot_0']
    end=['after_subscription','after_history']+[f'kline_{i}_{s}' for i in (1,2) for s in BENCHMARKS]
    _require(names in [(normal+extra+end)[:m] for extra in ([],['snapshot_1'])],'unexpected REST request order')
    result.update(rest_attempted=n,rest_successful=m,previous_quota_restored=r.get('previous_quota_restored',False),
                  quota_release_verified=r.get('quota_release_verified',False),quota_now=r.get('subscription_before'))
    if not r.get('previous_quota_restored'):
        _require(n<=1 and 'stream' not in r and 'subscription_proposal' not in r,'subscribed despite unreconciled quota')
        return result
    _require(r.get('subscription_before')==ZERO_QUOTA,'quota first gate inconsistent')
    if 'selection' in r:result['snapshot']=_snapshot(r['selection'],plan,reads)
    if 'stream' not in r:return result
    _require('snapshot' in result and all(v==FRESH for v in result['snapshot']['benchmarks'].values())
        and result['snapshot']['selected_count']>=26,'stream without qualifying snapshot context')
    p=r['subscription_proposal'];stream=r['stream']
    _require(p.get('allocated')==34 and p.get('stock_minute_count')==26 and p.get('stock_book_count')==0
        and p.get('benchmark_count')==4 and p.get('remaining')==266 and p.get('book_roster_sha256')==digest(BENCHMARKS)
        and p.get('admitted_for_execution') is False and _count(r.get('original_cohort_overlap'),0,26),
        'incorrect allocated recovery scope')
    _require(stream.get('allocated_planned')==34 and stream.get('window_minutes')==5 and stream.get('tail_seconds')==15,
        'wrong stream scope')
    result.update(allocated=34,original_cohort_overlap=r['original_cohort_overlap'],own_session_ack=stream.get('cleanup_ack'),
        connection_closed=stream.get('connection_closed'),subscription_after=r.get('subscription_after'))
    if 'receipt' not in stream:return result
    x=stream['receipt'];s,e,t,a=map(timestamp,(x['planned_start'],x['planned_end'],x['planned_tail'],x['last_observed_through']))
    _require(o<=s<e<t<=c and e-s==5*M and t-e==TAIL and s-M<=a<=t and s>=start
        and s.second==0 and s.microsecond==0 and x.get('retained_raw_frames')==0
        and x.get('admitted_for_execution') is False and x.get('final_bar_semantics_verified') is False
        and _count(x.get('state_high_water'),0,188) and _count(x.get('benchmark_boundary_states'),0,40)
        and _count(x.get('frames'),0,FRAME_LIMIT+1) and _count(x.get('wire_bytes'),0,WIRE_LIMIT+MESSAGE_LIMIT)
        and _count(x.get('warmup_frames'),0,x['frames']) and _count(x.get('observed_frames'),0,x['frames']-x['warmup_frames']),
        'invalid finite stream horizon or state')
    cp=x.get('checkpoints')
    reached=sum(s+(j+1)*M<=a for j in range(5))
    eligible=30*sum(s+(j+1)*M<a for j in range(5))
    _require(isinstance(cp,list) and len(cp)==x.get('reached_minute_boundaries')==reached,'incorrect reached boundaries')
    result['checkpoints']=[_window(v,s+(i+1)*M,30*(i+1),30*i) for i,v in enumerate(cp)]
    result['actual_window']=_window(x['actual_receipt'],a,150,eligible)
    result.update(frames=x['frames'],wire_bytes=x['wire_bytes'],reached_boundaries=reached,
                  planned_start=s.isoformat(),actual_through=a.isoformat(),transport_continuity=x.get('transport_continuity'),
                  schema_presence_counts=x.get('schema_presence_counts',{}),stop_reason=x.get('stop_reason'))
    complete=(stream.get('status')=='completed_diagnostic_only' and x.get('status')=='completed_diagnostic_only'
              and x.get('transport_continuity') is True and a==t and stream.get('auth_confirmed') is True
              and stream.get('subscription_confirmed') is True)
    result['complete_window']=complete
    cleanup=(r.get('subscription_after')==ZERO_QUOTA and r.get('history_before')==r.get('history_after')
             and r.get('quota_release_verified') is True and stream.get('cleanup_ack') is True
             and stream.get('connection_closed') is True and r.get('cleanup_gate',{}).get('cleanup_confirmed') is True)
    result['cleanup_confirmed']=cleanup
    if r.get('status')=='completed_recovery_diagnostic_only':
        _require(complete and cleanup and m==n and n in (14,15),'claimed recovery completion without scope')
        # Attest that all eight reference requests occurred after the actual window,
        # and each round's second request followed completion of the full first round +1m.
        refs=reads[-8:]
        _require(timestamp(refs[0]['requested_at'])>=e+M and timestamp(refs[4]['requested_at'])>=timestamp(refs[3]['received_at'])+M,
            'invalid independent reference timing')
        result['benchmark_stability']=_stability(r['benchmark_stability'])
        result['diagnostic_completed']=True
    return result

def actual_frozen_plan(raw, artifact):
    """Require exact trusted zipper already independently fetched by ID."""
    r=artifact.get('workflow_run',{})
    _require(len(raw)==artifact.get('size_in_bytes') and len(raw)<=10*1024*1024
        and sha256(raw).hexdigest()==FROZEN_HASH and artifact.get('digest')=='sha256:'+FROZEN_HASH
        and artifact.get('id')==FROZEN_ARTIFACT and r.get('id')==FROZEN_RUN
        and r.get('head_branch')=='main' and artifact.get('expired') is False,
        'wrong frozen archive')
    with ZipFile(BytesIO(raw)) as z:
        _require(z.namelist()==['session.json'] and z.getinfo('session.json').file_size<=10*1024*1024,
                 'wrong frozen archive contents')
        session=z.read('session.json')
    return verified_frozen(session,dict(session=DAY,artifact_id=FROZEN_ARTIFACT,run_id=FROZEN_RUN,
          archive_sha256=FROZEN_HASH,published_at=artifact['created_at'],session_sha256=sha256(session).hexdigest()))


def main():
    # Receipts must be obtained independently from authenticated GitHub
    # metadata; local JSON alone does not confer authenticity.
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('recovery_zip',type=Path)
    p.add_argument('frozen_zip',type=Path)
    p.add_argument('receipts_json',type=Path)
    a=p.parse_args()
    q=json.loads(a.receipts_json.read_text(),object_pairs_hook=unique_object,parse_constant=invalid_constant)
    plan=actual_frozen_plan(a.frozen_zip.read_bytes(),q['frozen_artifact'])
    summary=verify_archive(a.recovery_zip.read_bytes(),q['artifact'],q['run'],q['workflow'],q['job'])
    print(json.dumps(assess(summary,plan),indent=2,sort_keys=True))


if __name__=='__main__':main()
