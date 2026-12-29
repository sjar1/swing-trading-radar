"""Independent read-only scorecard for the authorized Dec29 aggregate receipt.

The strict stream cutoff excludes all messages at/after the final minute's
close. Report that structural right-censoring separately: a five-minute
pilot can show at most four post-hypothetical-close updates per stock.
No raw prices, credentials, network, strategies, or workflow changes.
"""
from datetime import datetime,timedelta
from math import ceil
from hashlib import sha256,sha1
from io import BytesIO
from zipfile import ZipFile
import json,re

from bot2_crossfeed_asof import _dt,M
from bot2_moomoo_readonly import BENCHMARKS
from bot2_ranked_data_challenger import _validate_plan,FRESH,TARGET,VERSION,batches
from bot2_holdout_intake import unique_object,invalid_constant

DAY='2026-12-29'
REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
PATH='.github/workflows/bot2-moomoo-quote-pilot.yml'
BLOB='9e96daaa5cd1328e68d893b86f7dbea501a8f73c'
PIN='6846e93ba17b458f85a35f9aa0f889a3358647c7'
HEX=re.compile(r'[a-f0-9]{64}')
MAX_ZIP=256*1024
FIRST_AUTHORIZED_DISPATCH=datetime.fromisoformat('2026-12-29T10:15:00-06:00')
SNAPSHOT_STATES={FRESH,'ambiguous','missing','permission_denied','unsupported','invalid_symbol','other_skip',
    'invalid_or_future_timestamp','date_mismatch','outside_regular_session','stale_snapshot',
    'security_status_unverified','invalid_last_price','invalid_spread','invalid_size',
    'unavailable_batch','unrequested'}


def _count(x,lo=0,hi=None):
    return type(x) is int and x>=lo and (hi is None or x<=hi)


def _digest(x):
    return isinstance(x,str) and HEX.fullmatch(x) is not None


def verify_archive(raw, artifact, run, workflow, job):
    """Require independently fetched GitHub immutable metadata, ZIP and job."""
    rid=run.get('id');a=artifact.get('workflow_run',{});h=run.get('head_sha','')
    if (not _count(rid,1) or not re.fullmatch(r'[a-f0-9]{40}',h)
        or run.get('path')!=PATH or run.get('head_branch')!=BRANCH
        or run.get('event')!='workflow_dispatch' or run.get('run_attempt')!=1
        or run.get('status')!='completed' or run.get('conclusion')!='success'
        or run.get('actor',{}).get('login')!='sjar1' or run.get('repository',{}).get('full_name')!=REPO
        or run.get('head_repository',{}).get('full_name')!=REPO):
        raise ValueError('unverified pilot dispatch')
    if (not isinstance(raw,bytes) or not 0<len(raw)<=MAX_ZIP
        or not _count(artifact.get('id'),1) or artifact.get('name')!='bot2-moomoo-stream-pilot-'+str(rid)
        or artifact.get('expired') is not False or artifact.get('size_in_bytes')!=len(raw)
        or artifact.get('digest')!='sha256:'+sha256(raw).hexdigest()
        or a.get('id')!=rid or a.get('head_branch')!=BRANCH or a.get('head_sha')!=h
        or not _count(run['repository'].get('id'),1) or not _count(run['head_repository'].get('id'),1)
        or a.get('repository_id')!=run['repository']['id'] or a.get('head_repository_id')!=run['head_repository']['id']):
        raise ValueError('unverified pilot artifact')
    from bot2_moomoo_readonly import NY
    created=_dt(artifact['created_at'])
    dispatch,run_start,run_end=map(_dt,(run['created_at'],run['run_started_at'],run['updated_at']))
    if (not FIRST_AUTHORIZED_DISPATCH<=dispatch<=run_start<=created<=run_end
        or dispatch.astimezone(NY).date().isoformat()!=DAY or created.astimezone(NY).date().isoformat()!=DAY):
        raise ValueError('wrong pilot publication date')
    body=workflow.get('content','').encode();blob=sha1(('blob '+str(len(body))+'\0').encode()+body).hexdigest()
    if workflow.get('ref')!=h or workflow.get('sha')!=BLOB or blob!=BLOB or PIN.encode() not in body:
        raise ValueError('wrong immutable authorized pilot workflow')
    steps=job.get('steps',[])
    required=('Gate one and only one authorized December 29 regular-session dispatch',
          'Verify immutable isolated stream pilot sources',
          'Verify pre-open frozen universe from the exact trusted expanded workflow',
          'Prepare exact WebSocket dependency and run credential-free tests',
          'One five-minute quote-only streaming diagnostic','Preserve aggregate diagnostics only')
    if (job.get('run_id')!=rid or not _count(job.get('id'),1)
        or job.get('status')!='completed' or job.get('conclusion')!='success'
        or not all(any(s.get('name')==k and s.get('conclusion')=='success' for s in steps) for k in required)):
        raise ValueError('unverified live diagnostic job')
    with ZipFile(BytesIO(raw)) as z:
        members=z.infolist()
        if len(members)!=1 or members[0].filename!='summary.json' or not 0<members[0].file_size<=MAX_ZIP or members[0].flag_bits&1:
            raise ValueError('unexpected/nonaggregate artifact')
        with z.open(members[0]) as f:data=f.read(MAX_ZIP+1)
        if len(data)!=members[0].file_size:raise ValueError('wrong summary size')
    report=json.loads(data,object_pairs_hook=unique_object,parse_constant=invalid_constant)
    if not isinstance(report,dict):raise ValueError('wrong aggregate receipt type')
    if report.get('status')=='completed_diagnostic_only':
        if not run_start<=_dt(report['started_at'])<_dt(report['finished_at'])<=created:
            raise ValueError('completed receipt outside actual run/publication window')
    return report


def _quota(q,history=False):
    return (isinstance(q,dict) and q.get('status')=='verified' and
        all(_count(q.get(k)) for k in ('total','used','remaining')) and q['total']==300
        and q['remaining']==max(0,q['total']-q['used']) and
        (not history or _count(q.get('reserved')) and _count(q.get('available')) and
         q['available']==max(0,q['total']-q['used']-q['reserved'])))


def _age(x,limit):
    if (not isinstance(x,dict) or set(x)!={'5','15','30'} or
            not all(_count(v,0,limit) for v in x.values()) or not x['5']<=x['15']<=x['30']):
        raise ValueError('invalid snapshot age partition')


def _window(r,start,n):
    end=start+n*M
    if (r.get('status')!='diagnostic_only' or r.get('expected_symbols')!=30
        or r.get('expected_book_symbols')!=30 or _dt(r['start'])!=start or _dt(r['cutoff'])!=end
        or r.get('final_bar_semantics_verified') is not False or r.get('admitted_for_execution') is not False
        or r.get('independently_timed_national_bbo')!=0 or set(r.get('labels',{}))!={'open_label','close_label'}):
        raise ValueError('wrong aggregate observation window')
    labels={}
    eligible=30*(n-1);expected=30*n
    for name,x in r['labels'].items():
        post=x.get('post_hypothetical_close_updates'); seen=x.get('observed_labels')
        b=x.get('benchmarks',{})
        if (x.get('expected')!=expected or not _count(post,0,eligible)
            or not _count(seen,post,expected) or x.get('missing_or_unfinalized')!=expected-post
            or not _count(x.get('invalid_or_conflicting_latest'),0,seen-post)
            or x.get('fully_supported_symbols')!=0 or set(b)!=set(BENCHMARKS)
            or not all(_count(v,0,n-1) for v in b.values())
            or not sum(b.values())<=post<=sum(b.values())+26*(n-1)):
            raise ValueError('inconsistent or impossible post-close count')
        labels[name]=dict(expected=expected,structurally_right_censored=30,
            eligible_for_post_close_observation=eligible,observed_post_close=post,
            eligible_missing_or_unfinalized=eligible-post,eligible_fraction=post/eligible if eligible else None,
            cohort_observed=post-sum(b.values()),cohort_eligible=26*(n-1),
            benchmarks=b, benchmark_eligible_each=n-1)
    f=r.get('fresh_explicit_venue_book_symbols')
    if (not _count(f,0,30) or not _count(r.get('fresh_explicit_venue_books'),f,2*f)
        or r.get('book_symbols_without_fresh_explicit_venue')!=30-f):
        raise ValueError('inconsistent book counts')
    return dict(cutoff=end.isoformat(),labels=labels,book_symbols_fresh_5s=f,
                book_symbols_expected=30,book_target=ceil(.95*30))


def assess(report,plan,frozen_meta):
    """Verify scope/counts against an independently recovered frozen plan.

    Actual selected symbol membership is not retained, only digest. Do not
    claim exact independent reconstruction or publication-time bar finality.
    """
    eligible,o,c=_validate_plan(plan)
    if (plan.get('session')!=DAY or report.get('schema')!='bot2_moomoo_ranked_stream_pilot_v1'
        or report.get('mode')!='READ_ONLY_DATA_DIAGNOSTIC' or type(report.get('orders_submitted')) is not int
        or report['orders_submitted']!=0 or report.get('admitted_for_execution') is not False):
        raise ValueError('wrong isolated receipt')
    if report.get('status')!='completed_diagnostic_only':
        return dict(status='not_completed',pilot_status=report.get('status'),live_data_validated=False,
                    execution_admitted=False,requires_new_authorization_for_retry=True)
    if (report.get('session')!=DAY or report.get('frozen_artifact')!=frozen_meta.get('artifact_id')
        or report.get('frozen_archive_sha256')!=frozen_meta.get('archive_sha256')
        or not _digest(report.get('frozen_archive_sha256')) or
        any(report.get(k)!=plan[k] for k in ('snapshot_id','ranked_sha256','eligible_sha256'))):
        raise ValueError('wrong frozen lineage')
    start,finish=map(_dt,(report['started_at'],report['finished_at']))
    if (not max(o+M,FIRST_AUTHORIZED_DISPATCH)<=start<c-8*M or not start<finish<=c+M
        or report.get('rest_max')!=7 or not _count(report.get('rest_attempted'),6,7)
        or report.get('rest_successful')!=report['rest_attempted']):
        raise ValueError('wrong request/time budget')
    p=report.get('permissions',{})
    if (p.get('status')!='granted' or p.get('us_stock_level')!='LV3'
        or p.get('nasdaq_totalview') is not True or p.get('arca') is not True):
        raise ValueError('entitlements not independently reported')
    sb,sa,hb,ha=(report.get(k) for k in ('subscription_before','subscription_after','history_before','history_after'))
    if (not _quota(sb) or not _quota(sa) or not _quota(hb,True) or not _quota(ha,True)
        or sb!=sa or hb!=ha or sb['remaining']<76 or report.get('quota_release_verified') is not True):
        raise ValueError('quota cleanup unverified')
    sel=report['selection'];n=sel.get('selected_count');cnt=sel.get('snapshot_status_counts',{})
    if (sel.get('version')!=VERSION or sel.get('snapshot_id')!=plan['snapshot_id'] or sel.get('prior_eligible')!=len(eligible)
        or sel.get('prior_ineligible')!=500-len(eligible) or sel.get('target')!=TARGET or
        not _count(n,26,TARGET) or sel.get('shortfall')!=TARGET-n or
        set(sel.get('benchmarks',{}))!=set(BENCHMARKS) or any(v!=FRESH for v in sel['benchmarks'].values())
        or not _digest(sel.get('selected_sha256')) or 'selected' in sel
        or set(cnt)-SNAPSHOT_STATES or not all(_count(x) for x in cnt.values()) or sum(cnt.values())!=len(eligible)
        or n!=min(TARGET,cnt.get(FRESH,0)) or sel.get('independent_bbo')!=0
        or sel.get('admitted_for_execution') is not False or not _count(sel.get('selected_from_reserve'),0,n)):
        raise ValueError('inconsistent ranked selection evidence')
    first,reserve=batches(plan);first_count=len(first)-len(BENCHMARKS);reserve_count=len(reserve)
    fresh=cnt.get(FRESH,0);selected_reserve=sel['selected_from_reserve']
    # 3 preflight + 1/2 snapshot + 2 cleanup requests. The second batch
    # is only called on a first-cutoff shortfall; previously observed fresh
    # names cannot become fresh later if they failed at the first cutoff.
    if sel.get('need_reserve') is not False:
        raise ValueError('completed receipt still requires reserve')
    if report['rest_attempted']==6:
        if cnt.get('unrequested',0)!=reserve_count or selected_reserve!=0 or fresh>first_count or (reserve_count and n<TARGET):
            raise ValueError('impossible one-batch selection')
    elif (not reserve_count or cnt.get('unrequested',0)!=0 or
          not max(0,n-min(first_count,TARGET-1))<=selected_reserve<=min(n,reserve_count) or
          fresh>min(first_count,TARGET-1)+reserve_count):
        raise ValueError('impossible reserve selection')
    for k,lim in (('eligible_snapshot_age_counts',len(eligible)),('selected_snapshot_age_counts',n),('benchmark_snapshot_age_counts',4)):
        _age(sel[k],lim)
    if (sel['eligible_snapshot_age_counts']['30']!=cnt.get(FRESH,0) or
        sel['selected_snapshot_age_counts']['30']!=n or sel['benchmark_snapshot_age_counts']['30']!=4 or
        any(not max(0,sel['eligible_snapshot_age_counts'][k]-(fresh-n))<=sel['selected_snapshot_age_counts'][k]<=sel['eligible_snapshot_age_counts'][k] for k in ('5','15','30'))):
        raise ValueError('inconsistent age coverage')
    q=report['subscription_proposal']
    if (q.get('status')!='proposal_only' or q.get('allocated')!=60 or q.get('stock_minute_count')!=26
        or q.get('stock_book_count')!=26 or q.get('benchmark_count')!=4 or q.get('gap_to_requested_stock_count')!=0
        or q.get('remaining')!=sb['remaining']-60 or q.get('network_calls')!=0
        or q.get('admitted_for_execution') is not False or not _digest(q.get('bar_roster_sha256'))
        or q.get('book_roster_sha256')!=q['bar_roster_sha256'] or 'kline' in q or 'order_book' in q):
        raise ValueError('wrong authorized stream allocation')
    stream=report['stream'];s,e=map(_dt,(stream['observation_start'],stream['observation_end']))
    if (stream.get('status')!='completed_diagnostic_only' or stream.get('allocated_planned')!=60
        or not all(stream.get(k) is True for k in ('auth_confirmed','subscription_confirmed','cleanup_ack','connection_closed'))
        or stream.get('window_minutes')!=5 or not _count(stream.get('frames_received'),0,100000)
        or not _count(stream.get('warmup_frames'),0,100000)
        or not _count(stream.get('observed_wire_bytes'),0,32*1024*1024)
        or stream['observed_wire_bytes']<2*stream['frames_received']
        or not start<=_dt(sel['cutoff'])<=s<e<=min(c,finish) or e-s!=5*M or s.second or s.microsecond
        or not isinstance(stream.get('minute_boundary_receipts'),list) or len(stream['minute_boundary_receipts'])!=5
        or stream['receipt']!=stream['minute_boundary_receipts'][-1]):
        raise ValueError('unverified bounded stream/cleanup evidence')
    windows=[_window(r,s,i) for i,r in enumerate(stream['minute_boundary_receipts'],1)]
    # One KLINE frame is for one symbol; a later frame may carry many labels.
    # Do not sum the two competing label hypotheses. One book frame identifies
    # at most one explicit symbol/venue. These are necessary lower bounds, not
    # a reconstruction of the individual wire frames or per-prefix arrivals.
    for i,r in enumerate(stream['minute_boundary_receipts'],1):
        kline_min=max(ceil(x['observed_labels']/i) for x in r['labels'].values())
        if (kline_min+r['fresh_explicit_venue_books']>stream['frames_received']
            or r.get('frame_counts',{}).get('outside_observation_window',0)!=0
            or r.get('frame_counts',{}).get('malformed_frame',0)!=0):
            raise ValueError('impossible frame support for aggregate')
    last=windows[-1]
    return dict(status='transport_smoke_completed_data_diagnostic_only',rest_requests=report['rest_attempted'],
        quota_release_verified=True,frames_received=stream['frames_received'],selected_count=n,
        snapshot_shortfall=TARGET-n,selected_from_reserve=selected_reserve,snapshot_batches=report['rest_attempted']-5,
        selected_symbol_membership_independently_reconstructed=False,
        snapshot_ages=sel['selected_snapshot_age_counts'],prior_eligible=len(eligible),
        structural_note='last minute right-censored at each cutoff; full finality unverified',
        windows=windows,primary_window=last,
        any_label_candidate_cohort_99pct=any(x['cohort_observed']>=ceil(.99*x['cohort_eligible']) and
            all(v==x['benchmark_eligible_each'] for v in x['benchmarks'].values()) for x in last['labels'].values()),
        meets_venue_context_target=last['book_symbols_fresh_5s']>=last['book_target'],
        live_data_validated=False,finality_verified=False,execution_admitted=False,orders_submitted=0,
        scaling_or_retry_authorized=False)
