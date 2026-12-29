"""Read-only time-of-day data health for the pinned legacy research scan.

This is NOT the expanded 500-stock strategy, decision-time quote evidence,
a trade replay or a holdout. Uses only already published aggregate receipts.
56 fixed requested names, 54 may be present; absent names remain in denominator.
"""
from collections import Counter
from datetime import timedelta
from hashlib import sha1,sha256
from io import BytesIO
from zipfile import ZipFile
import json,re
from bot2_data_confidence import timestamp
from bot2_holdout_intake import unique_object,invalid_constant

ROSTER=tuple("BOX GTLB HIMS PUBM SHAK UPST ACHR AI ALKT AMBA APPS ARRY BBAI BL BRZE CARG CLSK CRNC CRSR DLO DOCN DV EOLS FIVN FLNC FOUR GDRX INOD IOVA KLIC LZ MARA NABL NCNO NVTS OPEN PAYO PD PLUG PRCT PTON QDEL RAMP RIOT RUN RXRX SOUN SPT STNE TDOC TMDX VERX VICR WULF YEXT ZETA".split())
LIVE=ROSTER[:6]
PROXIES={'DIA','SPY','QQQ','IWM'}
PIN='afae0390020a4bdb003d3f74fd949337724ff795'
WORKFLOW_BLOB='61520e1cf9758e220b57b310baeb57345588790a'
M=timedelta(minutes=1)

def require(test,reason):
    if not test:raise ValueError(reason)
def count(v,n):return type(v) is int and 0<=v<=n
def names(rows,allowed):
    require(isinstance(rows,list) and all(isinstance(s,str) for s in rows)
            and len(set(rows))==len(rows) and set(rows)<=set(allowed),'bad roster subset')
    return set(rows)

def load(raw,artifact):
    """Caller independently verifies exact pinned run, job steps and upload log.
    This loader additionally validates archive identity/size/schema/JSON."""
    require(isinstance(raw,bytes) and 0<len(raw)<=1024*1024 and
            artifact['name']=='bot2-read-only-scan' and artifact['expired'] is False and
            artifact['size_in_bytes']==len(raw) and artifact['digest']=='sha256:'+sha256(raw).hexdigest(),
            'legacy archive identity')
    with ZipFile(BytesIO(raw)) as z:
        require(len(z.infolist())==2 and set(z.namelist())=={'intraday_engine.json','bot2_forward.json'}
                and all(0<i.file_size<=2*1024*1024 and not i.flag_bits&1 for i in z.infolist()),'legacy ZIP shape')
        docs=[json.loads(z.read(k),object_pairs_hook=unique_object,parse_constant=invalid_constant)
              for k in ('intraday_engine.json','bot2_forward.json')]
    return docs

def _feed(row,o,close,now,feed):
    require(row['status']=='partial','not a partial observation')
    t,shared=map(timestamp,(row['through'],row['shared_cutoff']))
    expected=now.replace(second=0,microsecond=0)-M-(20*M if feed=='SIP' else 0*M)
    same=now.replace(second=0,microsecond=0)-21*M
    require(o<=shared<=t<close and t==expected and shared==same,'cutoff mismatch')
    absent=names(row['coverage_check']['absent'],ROSTER);missing=names(row['coverage_check']['missing_proxy'],PROXIES)
    available=row['available'];n=len(ROSTER)
    require(type(available) is int and available==n-len(absent),'available roster count')
    c=row['coverage_check'];before,after=c['before'],c['after']
    for x in (before,after):
        require(set(x)=={'current','continuous','usable'} and all(count(x[k],available) for k in x)
                and x['usable']<=x['current'] and x['continuous']<=x['current'],'invalid coverage counts')
    require(all(before[k]<=after[k] for k in before) and row['current']==after['current'],'retry not monotone')
    restored=0
    require(isinstance(c['recovered'],dict) and set(c['recovered'])<=set(ROSTER)|PROXIES,'recovery scope')
    for sym,rows in c['recovered'].items():
        times=[timestamp(x) for x in rows]
        require(len(times)==len(set(times)) and all(o<=v<=t and (v-o)%M==timedelta(0) for v in times),'restored minute scope')
        restored+=len(times)
    if restored==0:require(before==after,'claimed recovery without bars')
    subset=names(row['shared_usable'],set(ROSTER)-absent)
    if t==shared:require(len(subset)==after['usable'],'shared/own mismatch')
    # Counts are per receipt, not independent outcomes. Do not sum cumulative
    # trials across sampled snapshots. Expose statuses, not P&L from partials.
    outcomes=Counter();partial_candidates=0
    for group in ('rows','trials'):
        require(isinstance(row[group],list),'missing candidate list')
        for item in row[group]:
            require(item['symbol'] in ROSTER and o<=timestamp(item['decision'])<=t+M,'candidate scope')
            require(isinstance(item['signal'],str) and isinstance(item['outcome'],str),'candidate status missing')
            outcomes[item['signal']+'/'+item['outcome']]+=1;partial_candidates+=1
    return dict(through=t,shared=shared,available=available,absent=absent,missing=missing,
                own=after,restored=restored,usable=subset,candidate_status=dict(outcomes),candidate_rows=partial_candidates)

def review(live,forward,artifact,day):
    """Verified partial receipts only, with exact fixed scan identity assumed
    from independently checked producer workflow and pin."""
    for r in (live,forward):
        require(r['mode']=='PAPER_DRY_RUN' and type(r['orders_submitted']) is int and r['orders_submitted']==0,'not read-only')
    pub=timestamp(artifact['created_at']);now=timestamp(forward['as_of']);scan=timestamp(live['generated_at'])
    require(live['session']['date']==day and now.date().isoformat()==day and scan<=now<=pub and pub-now<=10*M,'session/publication chronology')
    o,c=map(timestamp,(live['session']['open'],live['session']['close']))
    require(c-o==390*M and o<=scan<=now<c and live['status']=='scanned','regular partial scan required')
    require(live['universe_size']==len(LIVE),'wrong live roster')
    # This specific data-health report concerns a no-signal scan. If a later
    # scan has signals, use a different review rather than misclassify them.
    require(live['signals']==[],'live signals need separate review')
    ds=live['diagnostics'];require(isinstance(ds,list) and len(ds)==len(LIVE) and
            {x['symbol'] for x in ds}==set(LIVE),'incomplete six-name observations')
    reasons={};ages={}
    for x in ds:
        require(x['reason']=='no_usable_bar_feed' and set(x['bar_feed_checks'])=={'iex','sip'},'different live diagnostic requires review')
        require(all(isinstance(v,str) for v in x['bar_feed_checks'].values()),'bad reason')
        reasons[x['symbol']]=dict(x['bar_feed_checks'])
        ob=x.get('feed_observations',{}).get('iex',{})
        if 'latest_bar_time' in ob:
            t=timestamp(ob['latest_bar_time']);require(o<=t<=scan,'bar timestamp scope')
            ages[x['symbol']]=(scan-t).total_seconds()
    ix,si=(_feed(forward['days'][day+' '+f],o,c,now,f) for f in ('IEX','SIP'))
    require(ix['shared']==si['shared'],'unmatched endpoints')
    a,b=ix['usable'],si['usable']
    # Historical SIP replay is descriptive only; deduplicate its signal
    # identities across receipts, never count as executable or realized.
    hist=live.get('historical_sip_replay')
    require(isinstance(hist,dict) and hist['mode']=='historical_sip_replay' and hist['orders_submitted']==0,'historical replay unavailable')
    hcut=timestamp(hist['cutoff']);require(o<=hcut<=scan-15*M,'immature historical replay')
    keys=set()
    for sym,r in hist['symbols'].items():
        require(sym in LIVE,'historical replay scope')
        for event in r.get('signals',[]):
            stamp=timestamp(event['bar_time']);require(o<=stamp<=hcut,'historical signal cutoff')
            k=(sym,stamp,event['strategy']);require(k not in keys,'duplicate replay signal');keys.add(k)
    return dict(artifact_id=artifact['id'],captured_at=now,shared_cutoff=ix['shared'],
                partition=dict(both=len(a&b),iex_only=len(a-b),sip_only=len(b-a),neither=len(set(ROSTER)-(a|b))),
                iex=ix,sip=si,live_reasons=reasons,bar_age_seconds=ages,historical_signal_keys=keys)

def compare(receipts):
    """Time-ordered partials of one regular day; no cross-day or cumulative summation."""
    require(bool(receipts),'no receipts')
    require(len({x['artifact_id'] for x in receipts})==len(receipts),'duplicate artifact')
    r=sorted(receipts,key=lambda x:x['shared_cutoff'])
    require(len({x['shared_cutoff'].date() for x in r})==1 and
            all(a['shared_cutoff']<b['shared_cutoff'] and a['captured_at']<b['captured_at'] for a,b in zip(r,r[1:])),
            'same-day distinct chronological cutoffs only')
    per_feed={}
    for f in ('iex','sip'):
        sets=[x[f]['usable'] for x in r];absent=[x[f]['absent'] for x in r]
        per_feed[f]=dict(always_usable=sorted(set.intersection(*sets)),ever_usable=sorted(set.union(*sets)),
                         never_usable=sorted(set(ROSTER)-set.union(*sets)),always_absent=sorted(set.intersection(*absent)),
                         no_bars_restored_all_samples=all(x[f]['restored']==0 for x in r))
    live={s:{f:dict(Counter(x['live_reasons'][s][f] for x in r)) for f in ('iex','sip')} for s in LIVE}
    rows=[dict(artifact_id=x['artifact_id'],shared_cutoff=x['shared_cutoff'].isoformat(),captured_at=x['captured_at'].isoformat(),
        partition=x['partition'],iex_own=x['iex']['own'],sip_own=x['sip']['own'],
        iex_missing_proxy=sorted(x['iex']['missing']),sip_missing_proxy=sorted(x['sip']['missing']),
        iex_restored=x['iex']['restored'],sip_restored=x['sip']['restored'],
        iex_candidate_status=x['iex']['candidate_status'],sip_candidate_status=x['sip']['candidate_status']) for x in r]
    h=set.union(*(x['historical_signal_keys'] for x in r))
    return dict(requested=len(ROSTER),sampled_cutoffs=len(r),distinct_regular_sessions=1,live_symbol_scans=len(LIVE)*len(r),
                live_signals=0,live_failures_by_symbol=live,distinct_historical_signal_count=len(h),
                per_feed=per_feed,samples=rows,admitted_for_execution=False,
                caveat='Same-day sampled retrospective health; usable bar support is not entry eligibility. Missing bars, delayed SIP and incomplete outcomes cannot establish profit. No extra market requests.')


def admit(day,raw,artifact,run,workflow,job,log):
    """Verify independently retrieved GitHub evidence before reading the ZIP.
    No network calls here. Fixed old research producer only; other revisions or
    incomplete logs remain unavailable instead of silently changing the scope.
    """
    repo='sjar1/swing-trading-radar'
    require(run.get('workflow_id')==455381634 and run.get('path')=='.github/workflows/bot2-strategy-validation.yml'
            and run.get('head_branch')=='main' and run.get('run_attempt')==1
            and run.get('event') in ('workflow_run','schedule') and run.get('status')=='completed' and run.get('conclusion')=='success'
            and run.get('repository',{}).get('full_name')==repo and run.get('head_repository',{}).get('full_name')==repo,
            'wrong producer run')
    m=artifact['workflow_run'];rid=run['id'];aid=artifact['id']
    require(type(rid) is int and rid>0 and type(aid) is int and aid>0 and
            m['id']==rid and m['head_branch']=='main' and m['head_sha']==run['head_sha'] and
            m['repository_id']==run['repository']['id'] and m['head_repository_id']==run['head_repository']['id'],
            'artifact owner/run mismatch')
    body=workflow['content'].encode('utf-8');blob=sha1(('blob '+str(len(body))+'\0').encode()+body).hexdigest()
    require(workflow['ref']==run['head_sha'] and workflow['sha']==blob==WORKFLOW_BLOB and
            re.findall(r'^\s*ref:\s*([0-9a-f]{40})\s*$',workflow['content'],re.M)==[PIN],'immutable workflow mismatch')
    require(job['run_id']==rid and job['name']=='scan' and job['conclusion']=='success' and job['status']=='completed',
            'wrong scan job')
    for step in ('Run actions/checkout@v4','Scan strategy without submitting orders',
                 'Record fixed strategy observations without execution','Run actions/upload-artifact@v4'):
        require(sum(x['name']==step and x['conclusion']=='success' for x in job['steps'])==1,'incomplete scan steps')
    require(re.search(r'git checkout --progress --force '+PIN+r'(?:\s|$)',log) and
            re.search(r'Artifact bot2-read-only-scan(?:\.zip)? (?:has been successfully uploaded!.*|successfully finalized\. )Artifact ID '+str(aid)+r'(?:\s|$)',log),
            'missing checkout/upload evidence')
    pub=timestamp(artifact['created_at'])
    require(timestamp(run['run_started_at'])<=timestamp(job['started_at'])<=pub<=timestamp(job['completed_at'])<=timestamp(run['updated_at']),
            'publication outside job')
    live,forward=load(raw,artifact)
    require(timestamp(job['started_at'])<=timestamp(live['generated_at']),'scan before job')
    return review(live,forward,artifact,day)
