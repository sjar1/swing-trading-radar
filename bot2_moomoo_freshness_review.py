"""Offline verification of the bounded matched-time freshness aggregate."""
from datetime import timedelta
from hashlib import sha1,sha256
from zipfile import ZipFile
from io import BytesIO
import json
from bot2_moomoo_rest_benchmark_review import require,unique,count,REPO,BRANCH,PATH
from bot2_moomoo_freshness_pilot import *

def verify_archive(raw,artifact,run,job,workflow,*,expected_run,expected_head,expected_pin,expected_blob):
    require(run.get('id')==expected_run and expected_run not in PRIOR_RUNS and run.get('run_attempt')==1
        and run.get('head_sha')==expected_head and run.get('head_branch')==BRANCH
        and run.get('path')==PATH and run.get('event')=='workflow_dispatch'
        and run.get('actor',{}).get('login')=='sjar1' and run.get('repository',{}).get('full_name')==REPO
        and run.get('head_repository',{}).get('full_name')==REPO and run.get('conclusion')=='success','wrong run')
    ar=artifact.get('workflow_run',{});body=workflow['content'].encode()
    require(artifact.get('name')==f'bot2-moomoo-matched-freshness-{expected_run}' and artifact.get('expired') is False
        and 0<len(raw)<=512*1024 and artifact.get('size_in_bytes')==len(raw)
        and artifact.get('digest')=='sha256:'+sha256(raw).hexdigest()
        and ar.get('id')==expected_run and ar.get('head_sha')==expected_head
        and ar.get('head_branch')==BRANCH and ar.get('repository_id')==run['repository']['id']
        and ar.get('head_repository_id')==run['head_repository']['id'],'wrong artifact')
    require(workflow.get('sha')==expected_blob and sha1(f'blob {len(body)}'.encode()+bytes([0])+body).hexdigest()==expected_blob
        and expected_pin.encode() in body,'wrong immutable workflow pin')
    required=('Gate exactly one authorized Dec29 matched freshness diagnostic','Verify immutable freshness source',
        'Run credential-free freshness regression tests','One no-subscription matched-time diagnostic','Preserve aggregate diagnostics only')
    require(job.get('run_id')==expected_run and job.get('conclusion')=='success'
        and all(any(s['name']==k and s.get('conclusion')=='success' for s in job['steps']) for k in required),'wrong job steps')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=512*1024,'unexpected archive contents')
        r=json.loads(z.read('summary.json'),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    require(stamp(run['created_at'])<=stamp(run['run_started_at'])<=stamp(r['started_at'])
        <=stamp(r.get('finished_at',r['started_at']))<stamp(artifact['created_at'])+timedelta(seconds=1)
        <=stamp(run['updated_at'])+timedelta(seconds=1),'bad publication chronology')
    return assess(r)

def sequence():
    z=[('moomoo','subscription_before'),('alpaca','quote_pre')]
    for i in (1,2):
        z+= [('moomoo',f'round_{i}_{ROSTER[0]}'),('alpaca',f'quote_{i}')]
        z+= [('moomoo',f'round_{i}_{s}') for s in ROSTER[1:4]]
        z+= [('alpaca',f'iex_{i}')]
        z+= [('moomoo',f'round_{i}_{s}') for s in ROSTER[4:]]
    return tuple(z+[('moomoo','subscription_after'),('alpaca','sip_mature')])

TIMING_KEYS=('candidate_available','previous_filter_available','later_stable_candidate','iex_minute_available',
             'quote_within_2s','quote_within_5s','stable_candidate_and_quote_5s')
PARTS=('agree','different','moomoo_only','reference_only','both_missing')
GROUPS={'benchmarks':BENCHMARKS,'cohort':COHORT,'all':ROSTER}

def assess(r):
    for k,v in base(stamp(r['started_at'])).items():
        if k not in ('status','moomoo_attempted','alpaca_attempted','receipts'):
            require(type(r.get(k)) is type(v) and r[k]==v,'wrong scope: '+k)
    start=stamp(r['started_at']);finish=stamp(r.get('finished_at',r['started_at']))
    require(start<=finish and (finish-start).total_seconds()<=MAX_WALL+2,'wrong wall time')
    n,m=r['moomoo_attempted'],r['alpaca_attempted'];reads=r['receipts'];expected=sequence()
    require(count(n,62) and count(m,6) and 0<=n+m-len(reads)<=1 and len(reads)<=68
        and tuple((x['provider'],x['name']) for x in reads)==expected[:len(reads)],'wrong request sequence')
    require(sum(p=='moomoo' for p,_ in expected[:n+m])==n and sum(p=='alpaca' for p,_ in expected[:n+m])==m,'wrong attempted providers')
    last=start;by={}
    for x in reads:
        require(set(x)=={'provider','name','requested_at','received_at'},'unexpected receipt fields')
        t,u=stamp(x['requested_at']),stamp(x['received_at'])
        require(last<=t<=u<=finish and OPEN<=t<=u<CLOSE,'receipt outside chronology')
        last=u;by[x['name']]=(t,u)
    if r.get('subscription_before')!=ZERO:
        require(n+m<=1 and 'results' not in r,'proceeded despite quota gate');return r
    if r['status']=='completed_diagnostic_only':
        require(n==62 and m==6 and len(reads)==68 and r.get('subscription_after')==ZERO and 'sip_mature' in by,'false completion')
    if 'results' not in r:
        require(n+m<=1,'missing decision cutoff');return r
    cut=stamp(r['decision_cutoff'])
    require((cut-OPEN)%(5*M)==timedelta(0) and OPEN+22*M<=cut<CLOSE-17*M
        and by['subscription_before'][1]<=cut-timedelta(seconds=10),'wrong predetermined cutoff')
    if 'round_1_DIA' in by:require(by['round_1_DIA'][0]>=cut,'first read before cutoff')
    if 'round_2_DIA' in by:require(by['round_2_DIA'][0]>=by['round_1_TTD'][1]+M,'independent round gap')
    if 'sip_mature' in by:require(by['sip_mature'][0]>=cut+16*M and r.get('subscription_after')==ZERO,'immature SIP or quota gate')
    names={s for s in by if s.startswith('round_')}
    require(set(r.get('row_census',{}))==names or r['status']!='completed_diagnostic_only','wrong row census')
    for z in r.get('row_census',{}).values():
        require(set(z)=={'returned','outside','future','duplicate','invalid'} and all(count(v,370) for v in z.values()),'invalid census')
    require(set(r['results'])=={'open_label','close_label'},'missing hypothesis')
    for y in r['results'].values():
        rows=y['symbols'];require(set(rows)==set(ROSTER) and set(y['groups'])==set(GROUPS),'wrong roster or group')
        for s,v in rows.items():
            require(v['state'] in ('missing_first','missing_later','revised','stable')
                and type(v['newest_is_target']) in (bool,type(None)) and count(v['stable_latest5'],5) and count(v['stable_latest22'],22)
                and v['stable_latest5']<=v['stable_latest22'],'wrong stable count')
            rr=by.get('round_1_'+s)
            if rr is None:
                require(v['first_receipt_after_cut_seconds'] is None and v['state']=='missing_first','unobserved first')
            else:require(v['first_receipt_after_cut_seconds']==(rr[1]-cut).total_seconds(),'wrong latency')
            for key,ref in [('first_22_vs_iex','iex_2'),('first_22_vs_mature_sip','sip_mature')]:
                x=v[key]
                if x is not None:require(ref in by and set(x)==set(PARTS) and all(count(q,22) for q in x.values()) and sum(x.values())==22,'wrong pair partition')
            for k in ('first_target_vs_iex','first_target_vs_mature_sip'):
                require(v[k] in (*PARTS,'unavailable'),'wrong target status')
            require(set(v['delays'])==set(map(str,DELAYS)),'wrong delays')
            previous_available=False
            for d in DELAYS:
                z=v['delays'][str(d)]
                require(set(z)==set(TIMING_KEYS) and all(type(q) is bool for q in z.values()),'wrong timing shape')
                require(not z['candidate_available'] or rr is not None and rr[0]>=cut and rr[1]<=cut+timedelta(seconds=d) and v['state']!='missing_first','future or missing candidate')
                require(not previous_available or z['candidate_available'],'nonmonotonic candidate availability')
                previous_available=z['candidate_available']
                require(not z['previous_filter_available'] or z['candidate_available'] and v['newest_is_target'] is False,'invalid prior filter')
                require(z['later_stable_candidate']==(z['candidate_available'] and v['state']=='stable'),'wrong stable candidate')
                require(not z['quote_within_2s'] or z['quote_within_5s'],'wrong quote age')
                require(z['stable_candidate_and_quote_5s']==(z['later_stable_candidate'] and z['quote_within_5s']),'wrong joint coverage')
                require(not z['iex_minute_available'] or 'iex_1' in by and by['iex_1'][1]<=cut+timedelta(seconds=d),'future IEX bar')
        for g,names in GROUPS.items():
            z=[rows[s] for s in names];x=y['groups'][g]
            recomputed=dict(expected=len(z),states=dict(Counter(v['state'] for v in z)),
                newest_is_target=sum(v['newest_is_target'] is True for v in z),
                complete_stable5=sum(v['stable_latest5']==5 for v in z),complete_stable22=sum(v['stable_latest22']==22 for v in z),
                target_vs_mature_sip=dict(Counter(v['first_target_vs_mature_sip'] for v in z)),
                target_vs_iex=dict(Counter(v['first_target_vs_iex'] for v in z)),
                delays={str(d):{k:sum(v['delays'][str(d)][k] for v in z) for k in TIMING_KEYS} for d in DELAYS})
            require(x==recomputed,'wrong group aggregate')
    for k,v in r.get('reference_counts',{}).items():require(k in by and k in ('iex_1','iex_2','sip_mature') and count(v,660),'wrong reference count')
    for k,v in r.get('quote_receipts',{}).items():
        require(k in by and k.startswith('quote') and stamp(v['requested_at'])==by[k][0] and stamp(v['received_at'])==by[k][1]
            and count(v['valid'],30) and count(v['within_5s'],v['valid']) and count(v['within_2s'],v['within_5s']),'invalid quote counts')
    return r

def main():
    """Read independently fetched metadata and archive; no provider access."""
    import argparse
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('archive',type=Path)
    p.add_argument('metadata',type=Path)
    p.add_argument('--run',type=int,required=True)
    p.add_argument('--head',required=True)
    p.add_argument('--pin',required=True)
    p.add_argument('--blob',required=True)
    p.add_argument('--scorecard',action='store_true')
    a=p.parse_args()
    metadata=json.loads(a.metadata.read_text(),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    r=verify_archive(a.archive.read_bytes(),**metadata,expected_run=a.run,expected_head=a.head,expected_pin=a.pin,expected_blob=a.blob)
    if a.scorecard:
        from bot2_moomoo_freshness_scoreboard import summarize
        r=summarize(r)
    print(json.dumps(r,indent=2,allow_nan=False))

if __name__=='__main__':main()
