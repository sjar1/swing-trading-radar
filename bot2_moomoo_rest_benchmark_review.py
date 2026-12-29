"""Independent aggregate receipt validation for one Dec29 REST-only pilot.
No market calls, credentials, raw data, trading or interpretation of finality.
"""
from datetime import datetime,timedelta
from hashlib import sha256,sha1
from io import BytesIO
from zipfile import ZipFile
import json
from bot2_moomoo_rest_benchmark_pilot import (NAMES,QUERY,ZERO,SCHEMA,OPEN,CLOSE,M,DAY,
    BENCHMARKS,MORNING,STREAM,union_bounds)

REPO='sjar1/swing-trading-radar'
BRANCH='bot2/read-only-launch-validation'
PATH='.github/workflows/bot2-moomoo-quote-pilot.yml'

def require(x,reason):
    if not x:raise ValueError(reason)

def stamp(s):
    t=datetime.fromisoformat(s)
    require(t.utcoffset() is not None,'naive timestamp');return t

def count(v,n):return type(v) is int and 0<=v<=n

def unique(pairs):
    d={}
    for k,v in pairs:
        require(k not in d,'duplicate JSON key');d[k]=v
    return d

def verify_archive(raw,artifact,run,job,workflow,*,expected_run,expected_head,expected_pin,expected_blob):
    require(run.get('id')==expected_run and run.get('run_attempt')==1 and run.get('head_sha')==expected_head
       and run.get('head_branch')==BRANCH and run.get('path')==PATH and run.get('event')=='workflow_dispatch'
       and run.get('actor',{}).get('login')=='sjar1' and run.get('repository',{}).get('full_name')==REPO
       and run.get('head_repository',{}).get('full_name')==REPO and run.get('conclusion')=='success','wrong run')
    ar=artifact.get('workflow_run',{});body=workflow['content'].encode()
    require(artifact.get('name')==f'bot2-moomoo-rest-benchmark-{expected_run}' and artifact.get('expired') is False
        and 0<len(raw)<=256*1024 and artifact.get('size_in_bytes')==len(raw)
        and artifact.get('digest')=='sha256:'+sha256(raw).hexdigest()
        and ar.get('id')==expected_run and ar.get('head_sha')==expected_head
        and ar.get('head_branch')==BRANCH and ar.get('repository_id')==run['repository']['id']
        and ar.get('head_repository_id')==run['head_repository']['id'],'wrong artifact')
    require(workflow.get('sha')==expected_blob and sha1(f'blob {len(body)}'.encode()+bytes([0])+body).hexdigest()==expected_blob
        and expected_pin.encode() in body,'wrong immutable workflow pin')
    required=('Gate exactly one authorized Dec29 REST benchmark diagnostic','Verify immutable REST-only source',
              'Run credential-free REST-only regression tests','One no-subscription benchmark diagnostic','Preserve aggregate diagnostics only')
    require(job.get('run_id')==expected_run and job.get('conclusion')=='success'
        and all(any(s['name']==k and s.get('conclusion')=='success' for s in job['steps']) for k in required),'wrong job steps')
    with ZipFile(BytesIO(raw)) as z:
        require(z.namelist()==['summary.json'] and 0<z.getinfo('summary.json').file_size<=256*1024,'unexpected archive contents')
        r=json.loads(z.read('summary.json'),object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError('nonfinite JSON')))
    require(stamp(run['created_at'])<=stamp(run['run_started_at'])<=stamp(r['started_at'])
        <=stamp(r.get('finished_at',r['started_at']))<stamp(artifact['created_at'])+timedelta(seconds=1)
        <=stamp(run['updated_at'])+timedelta(seconds=1),'bad publication chronology')
    return assess(r)

def assess(r):
    require(r.get('schema')==SCHEMA and r.get('session')==DAY.isoformat() and r.get('mode')=='READ_ONLY_DATA_DIAGNOSTIC'
        and type(r.get('orders_submitted')) is int and r['orders_submitted']==0
        and type(r.get('subscriptions_created')) is int and r['subscriptions_created']==0
        and all(r.get(k) is False for k in ('admitted_for_execution','final_bar_semantics_verified','live_quote_coverage_verified','historical_raw_retained'))
        and r.get('rest_max')==10 and r.get('bar_query')==QUERY,'wrong scope')
    start=stamp(r['started_at']);finish=stamp(r.get('finished_at',r['started_at']))
    require(start<=finish,'wrong receipt timing')
    a,s=r['rest_attempted'],r['rest_successful'];reads=r['rest_receipts']
    require(count(a,10) and count(s,a) and len(reads)==s and a-s<=1
        and tuple(x['name'] for x in reads)==NAMES[:s],'wrong REST sequence')
    last=start
    for x in reads:
        t,u=stamp(x['requested_at']),stamp(x['received_at'])
        require(last<=t<=u<=finish and OPEN<=t<=u<CLOSE,'receipt outside chronology');last=u
    if s>=6:require(stamp(reads[5]['requested_at'])>=stamp(reads[4]['received_at'])+M,'rounds not independent')
    if r.get('subscription_before')!=ZERO:
        require(a<=1 and 'windows' not in r,'proceeded despite quota gate')
        return r
    if r['status']=='completed_diagnostic_only':
        require(s==a==10 and r.get('subscription_after')==ZERO,'false completion')
    if 'windows' not in r:
        require(a<=1,'missing time denominator');return r
    cut=stamp(r['common_cutoff_exclusive'])
    require(OPEN<=cut<CLOSE and cut.second==cut.microsecond==0 and s>=1 and
        stamp(reads[0]['received_at'])>=cut+M and
        (s<2 or stamp(reads[1]['requested_at'])>=cut+M),'invalid frozen cutoff')
    expected={'elapsed':(OPEN,cut)}
    if MORNING[1]<=cut:expected['morning_55']=MORNING
    if STREAM[1]<=cut:expected['stream_5']=STREAM
    require(set(r['windows'])==set(expected),'incorrect matched windows')
    keys=('expected','round1_valid','round2_valid','missing_both','only_round1','only_round2','stable','revised',
          'not_stable','complete_stable_five_minute_blocks','expected_five_minute_blocks','longest_not_stable_run')
    for w,(o,c) in expected.items():
        x=r['windows'][w];n=int((c-o)/M)
        require(stamp(x['start'])==o and stamp(x['end'])==c and set(x['modes'])=={'open_label','close_label'},'wrong window')
        for mode,y in x['modes'].items():
            require(set(y['benchmarks'])==set(BENCHMARKS),'wrong benchmark set')
            total={k:0 for k in keys if k!='longest_not_stable_run'}
            for symbol,v in y['benchmarks'].items():
                require(set(v)==set(keys) and v['expected']==n and all(count(v[k],n) for k in keys),'invalid counts')
                require(v['missing_both']+v['only_round1']+v['only_round2']+v['stable']+v['revised']==n
                    and v['round1_valid']==v['only_round1']+v['stable']+v['revised']
                    and v['round2_valid']==v['only_round2']+v['stable']+v['revised']
                    and v['not_stable']==n-v['stable'] and v['expected_five_minute_blocks']==n//5
                    and v['complete_stable_five_minute_blocks']<=min(n//5,v['stable']//5)
                    and v['longest_not_stable_run']<=v['not_stable'],'invalid partition')
                for i in (1,2):
                    if f'round_{i}_{symbol}' not in [t['name'] for t in reads]:
                        require(v[f'round{i}_valid']==0,'unobserved response counted')
                for k in total:total[k]+=v[k]
            require(y['total']==total,'wrong total')
    if 'morning_55' in expected:
        require(r.get('morning_dia_iex_union_bounds')=={m:union_bounds(55,20,x['benchmarks']['DIA']['stable'])
             for m,x in r['windows']['morning_55']['modes'].items()},'invalid union bounds')
    return r
