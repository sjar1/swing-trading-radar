"""Offline independent receipt verification and count-only cross-feed bounds."""
from datetime import timedelta
from hashlib import sha1,sha256
from io import BytesIO
from zipfile import ZipFile
import json
from bot2_moomoo_rest_benchmark_review import require,stamp,count,unique,REPO,BRANCH,PATH
from bot2_moomoo_rest_benchmark_pilot import union_bounds
from bot2_moomoo_rest_cohort_pilot import *

def verify_archive(raw,artifact,run,job,workflow,*,expected_run,expected_head,expected_pin,expected_blob):
    require(run.get('id')==expected_run and expected_run not in PREVIOUS_RUNS and run.get('run_attempt')==1
        and run.get('head_sha')==expected_head and run.get('head_branch')==BRANCH
        and run.get('path')==PATH and run.get('event')=='workflow_dispatch'
        and run.get('actor',{}).get('login')=='sjar1' and run.get('repository',{}).get('full_name')==REPO
        and run.get('head_repository',{}).get('full_name')==REPO and run.get('conclusion')=='success','wrong run')
    ar=artifact.get('workflow_run',{});body=workflow['content'].encode()
    require(artifact.get('name')==f'bot2-moomoo-rest-cohort-{expected_run}' and artifact.get('expired') is False
        and 0<len(raw)<=512*1024 and artifact.get('size_in_bytes')==len(raw)
        and artifact.get('digest')=='sha256:'+sha256(raw).hexdigest()
        and ar.get('id')==expected_run and ar.get('head_sha')==expected_head
        and ar.get('head_branch')==BRANCH and ar.get('repository_id')==run['repository']['id']
        and ar.get('head_repository_id')==run['head_repository']['id'],'wrong artifact')
    require(workflow.get('sha')==expected_blob and sha1(f'blob {len(body)}'.encode()+bytes([0])+body).hexdigest()==expected_blob
        and expected_pin.encode() in body,'wrong immutable workflow pin')
    required=('Gate exactly one authorized Dec29 REST cohort diagnostic','Verify immutable REST-only source',
        'Run credential-free REST-only regression tests','One no-subscription cohort diagnostic','Preserve aggregate diagnostics only')
    require(job.get('run_id')==expected_run and job.get('conclusion')=='success'
        and all(any(s['name']==k and s.get('conclusion')=='success' for s in job['steps']) for k in required),'wrong job steps')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=512*1024,'unexpected archive contents')
        r=json.loads(z.read('summary.json'),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    require(stamp(run['created_at'])<=stamp(run['run_started_at'])<=stamp(r['started_at'])
        <=stamp(r.get('finished_at',r['started_at']))<stamp(artifact['created_at'])+timedelta(seconds=1)
        <=stamp(run['updated_at'])+timedelta(seconds=1),'bad publication chronology')
    return assess(r)

def assess(r):
    for k,v in base(stamp(r['started_at'])).items():
        if k not in ('status','rest_attempted','rest_successful','rest_receipts'):
            require(type(r.get(k)) is type(v) and r[k]==v,'wrong scope: '+k)
    start=stamp(r['started_at']);finish=stamp(r.get('finished_at',r['started_at']))
    require(start<=finish and (finish-start).total_seconds()<=MAX_WALL+2,'wrong wall time')
    a,s=r['rest_attempted'],r['rest_successful'];reads=r['rest_receipts']
    require(count(a,62) and count(s,a) and len(reads)==s and a-s<=1
        and tuple(x['name'] for x in reads)==NAMES[:s],'wrong REST sequence')
    last=start;by={}
    for x in reads:
        require(set(x)=={'name','requested_at','received_at'},'unexpected receipt fields')
        t,u=stamp(x['requested_at']),stamp(x['received_at'])
        require(last<=t<=u<=finish and OPEN<=t<=u<CLOSE,'receipt outside chronology')
        last=u;by[x['name']]=u
    if s>=32:require(stamp(reads[31]['requested_at'])>=stamp(reads[30]['received_at'])+M,'rounds not independent')
    if r.get('subscription_before')!=ZERO:
        require(a<=1 and 'windows' not in r,'proceeded despite quota gate')
        return r
    if r['status']=='completed_diagnostic_only':
        require(s==a==62 and r.get('subscription_after')==ZERO,'false completion')
    if 'windows' not in r:
        require(a<=1,'missing time denominator');return r
    cut=stamp(r['common_cutoff_exclusive'])
    require(OPEN<=cut<CLOSE and cut.second==cut.microsecond==0 and s>=1 and
        stamp(reads[0]['received_at'])>=cut+M and
        (s<2 or stamp(reads[1]['requested_at'])>=cut+M),'invalid frozen cutoff')
    expected={'elapsed':(OPEN,cut)}
    if MORNING[1]<=cut:expected['morning_55']=MORNING
    if STREAM[1]<=cut:expected['stream_5']=STREAM
    for n in (5,15,30):
        if cut-n*M>=OPEN:expected[f'ending_{n}']=(cut-n*M,cut)
    require(set(r['windows'])==set(expected),'incorrect matched windows')
    keys=('expected','round1_valid','round2_valid','missing_both','only_round1','only_round2','stable','revised',
          'not_stable','complete_stable_five_minute_blocks','expected_five_minute_blocks','longest_not_stable_run')
    for w,(o,c) in expected.items():
        x=r['windows'][w];n=int((c-o)/M)
        require(stamp(x['start'])==o and stamp(x['end'])==c and set(x['modes'])=={'open_label','close_label'},'wrong window')
        for y in x['modes'].values():
            rows=y['symbols'];require(set(rows)==set(ROSTER),'wrong roster')
            for symbol,v in rows.items():
                require(set(v)==set(keys) and v['expected']==n and all(count(v[k],n) for k in keys),'invalid counts')
                require(v['missing_both']+v['only_round1']+v['only_round2']+v['stable']+v['revised']==n
                    and v['round1_valid']==v['only_round1']+v['stable']+v['revised']
                    and v['round2_valid']==v['only_round2']+v['stable']+v['revised']
                    and v['not_stable']==n-v['stable'] and v['expected_five_minute_blocks']==n//5
                    and v['complete_stable_five_minute_blocks']<=min(n//5,v['stable']//5)
                    and v['longest_not_stable_run']<=v['not_stable'],'invalid partition')
                for i in (1,2):
                    if f'round_{i}_{symbol}' not in by:require(v[f'round{i}_valid']==0,'unobserved response counted')
            for group,names in [('benchmarks',BENCHMARKS),('cohort',COHORT),('total',ROSTER)]:
                sums={k:sum(rows[name][k] for name in names) for k in keys if k!='longest_not_stable_run'}
                sums.update(complete_symbols=sum(n>0 and rows[name]['stable']==n for name in names),symbols=len(names))
                require(y[group]==sums,'wrong group total')
    names={n for n in by if n.startswith('round_')}
    ages=r['latest_candidate_label_age_seconds'];ca=r['common_cutoff_age_seconds'];census=r['row_census']
    require(set(ages)==set(ca)==set(census)==names,'unmatched call diagnostics')
    for k in names:
        require(ca[k]==(by[k]-cut).total_seconds() and ca[k]>=60,'wrong cutoff age')
        require(ages[k] is None or type(ages[k]) in (float,int) and 0<=ages[k]<=(by[k]-OPEN).total_seconds(),'wrong label age')
        require(set(census[k])=={'status','returned','prior_or_extended','malformed','duplicates','invalid_value','latest_excluded','future_excluded'}
            and all(count(v,370) for a,v in census[k].items() if a!='status'),'wrong row census')
    counts={}
    for i in (1,2):
        for g,v in [('benchmark',BENCHMARKS),('cohort',COHORT)]:
            z=[ages.get(f'round_{i}_{s}') for s in v]
            counts[f'round_{i}_{g}']=dict(expected=len(v),missing=sum(a is None for a in z),
                within_seconds={str(n):sum(a is not None and 0<=a<=n for a in z) for n in (5,15,30,60,120,180)})
    require(r['label_age_counts']==counts,'wrong label freshness aggregation')
    return r

def matched_morning_bounds(r,morning):
    """Independent count-only union on exact prior roster, no price-level joining."""
    assess(r)
    require(morning.get('session')==DAY.isoformat() and morning.get('snapshot_id')==SNAPSHOT
        and tuple(morning['quality_cohort']['symbols'])==COHORT
        and stamp(morning['through'])==MORNING[1]-M,'unmatched source roster/time')
    result={}
    for m,w in r['windows']['morning_55']['modes'].items():
        result[m]={}
        for feed in ('iex','sip'):
            f=morning['feeds'][feed]['quality']
            require(f['quality_cohort']['expected_minutes']==55*26,'wrong denominator')
            result[m][feed]={'cohort':union_bounds(55*26,f['quality_cohort']['valid_minutes'],w['cohort']['stable']),
                'benchmarks':{s:union_bounds(55,f['proxy_minutes'][s],w['symbols'][s]['stable']) for s in BENCHMARKS}}
    return result
