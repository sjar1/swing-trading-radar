"""One authorized Dec29 30-symbol current-K-line diagnostic, aggregate only.

Pinned prior-only roster from trusted pre-open artifact 18139190455 (SHA256
bdb0c480706a839fc8dc8386ecc4986eba7132346ce94e4ee01f596a9c5e653f).
No new subscriptions, retries, prices in artifacts or execution admission.
"""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json,os,re,signal,time
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_moomoo_appkey import QuotePilot,_QuoteRequest,_REQUESTS
from bot2_moomoo_readonly import BENCHMARKS,code
from bot2_moomoo_pilot_run import quota_receipt,_safe_error
from bot2_moomoo_rest_benchmark_pilot import (
    DAY,OPEN,CLOSE,M,QUERY,ZERO,MORNING,STREAM,utcnow,_floor,parse_rows,coverage)

COHORT=('AAL','APLD','BB','BBWI','CAG','CIFR','CLF','CORZ','DKNG','FPS','FRVO','GAP',
        'HIMS','HL','INFQ','IREN','LYFT','OKLO','ONON','PL','PURR','QBTS','RGTI','RIOT','SLS','TTD')
ROSTER=BENCHMARKS+COHORT
COHORT_HASH='e483e98b281ce5471bc7194ffedcde7660acec7f0c36824af443d335284d3ffe'
ROSTER_HASH='cd68326f03858a825d2540465cbbee226c22ce8e9ef3c89cab0824c6102e48b5'
FROZEN_ARTIFACT=18139190455
FROZEN_HASH='bdb0c480706a839fc8dc8386ecc4986eba7132346ce94e4ee01f596a9c5e653f'
SNAPSHOT='a12142e64084624089150452dc3f55431e8efcdeaed27265937c00773dafa874'
PREVIOUS_RUNS=(52562076716,52566542345,52572596598)
NAMES=('subscription_before',*(f'round_{i}_{s}' for i in (1,2) for s in ROSTER),'subscription_after')
MAX_WALL=420
SCHEMA='bot2_moomoo_rest_cohort_pilot_v1'

def digest(names):return sha256(json.dumps(list(names),separators=(',',':')).encode()).hexdigest()

def validate_roster():
    if (len(COHORT)!=26 or len(ROSTER)!=30 or len(set(ROSTER))!=30 or
        digest(COHORT)!=COHORT_HASH or digest(ROSTER)!=ROSTER_HASH or len(NAMES)!=62):
        raise ValueError('frozen_roster_mismatch')

class CohortREST(QuotePilot):
    _minimum_interval_seconds=1.25
    def __init__(self,appkey,key,*,provider_quote_only_verified=False):
        validate_roster()
        super().__init__(appkey,key,provider_quote_only_verified=provider_quote_only_verified)
        self._requests={n:(_REQUESTS['subscription_quota'] if n.startswith('subscription_') else
          _QuoteRequest('GET',f'/api/v1.0/quote/{code(n.split("_")[-1])}/cur-kline',QUERY)) for n in NAMES}

def base(start):
    return dict(schema=SCHEMA,session=DAY.isoformat(),mode='READ_ONLY_DATA_DIAGNOSTIC',
        status='not_started',started_at=start.isoformat(),orders_submitted=0,subscriptions_created=0,
        admitted_for_execution=False,historical_raw_retained=False,final_bar_semantics_verified=False,
        live_quote_coverage_verified=False,price_agreement_across_feeds_verified=False,
        frozen_artifact=FROZEN_ARTIFACT,frozen_archive_sha256=FROZEN_HASH,snapshot_id=SNAPSHOT,
        original_cohort_sha256=COHORT_HASH,roster_sha256=ROSTER_HASH,roster_size=30,
        prior_runs=list(PREVIOUS_RUNS),rest_max=62,rest_attempted=0,rest_successful=0,
        rest_receipts=[],bar_query=QUERY,minimum_inter_round_seconds=60,wall_budget_seconds=MAX_WALL)

def total(rows,names):
    x=Counter();complete=0
    for s in names:
        r=rows[s];x.update({k:v for k,v in r.items() if k!='longest_not_stable_run'})
        complete+=r['expected']>0 and r['stable']==r['expected']
    return dict(x,complete_symbols=complete,symbols=len(names))

def collect(client,*,clock=utcnow,monotonic=time.monotonic,sleep=time.sleep):
    validate_roster();start=clock();deadline=monotonic()+MAX_WALL
    out=base(start);parsed={};censuses={};cut=None;last=start
    def check():
        nonlocal last
        t=clock()
        if not OPEN<=t<CLOSE or t<last or monotonic()>=deadline:raise ValueError('clock_or_window')
        last=t;return t
    def read(name):
        t=check()
        if deadline-monotonic()<16:raise ValueError('insufficient_wall_budget')
        out['rest_attempted']+=1
        payload=client.read(name);a=check()
        out['rest_successful']+=1
        out['rest_receipts'].append(dict(name=name,requested_at=t.isoformat(),received_at=a.isoformat()))
        return payload,a
    try:
        if not OPEN+10*M<=start<CLOSE-8*M:
            out['status']='outside_authorized_window';return out
        p,a=read(NAMES[0]);out['subscription_before']=quota_receipt(p);del p
        if out['subscription_before']!=ZERO:
            out['status']='previous_quota_not_restored';return out
        cut=_floor(check())-M
        out['common_cutoff_exclusive']=cut.isoformat()
        for i in (1,2):
            if i==2:
                target=last+M
                while check()<target:sleep(min(2,max(.001,(target-last).total_seconds())))
            for s in ROSTER:
                name=f'round_{i}_{s}';p,a=read(name)
                parsed[i,s],censuses[name]=parse_rows(p,s,a);del p
        p,a=read(NAMES[-1]);out['subscription_after']=quota_receipt(p);del p
        out['status']='completed_diagnostic_only' if out['subscription_after']==ZERO else 'post_quota_unverified'
    except Exception as exc:
        out['status']='stopped_or_unavailable';out['reason']=_safe_error(exc)
    finally:
        out['finished_at']=clock().isoformat()
        if cut is not None:
            out['row_census']=censuses
            windows={'elapsed':(OPEN,cut)}
            for label,(a,b) in [('morning_55',MORNING),('stream_5',STREAM)]:
                if b<=cut:windows[label]=(a,b)
            for n in (5,15,30):
                if cut-n*M>=OPEN:windows[f'ending_{n}']=(cut-n*M,cut)
            out['windows']={}
            for k,(a,b) in windows.items():
                w=dict(start=a.isoformat(),end=b.isoformat(),modes={})
                for mode,offset in [('open_label',0),('close_label',1)]:
                    rows={s:coverage(parsed.get((1,s),{}),parsed.get((2,s),{}),a,b,offset) for s in ROSTER}
                    w['modes'][mode]=dict(symbols=rows,benchmarks=total(rows,BENCHMARKS),
                        cohort=total(rows,COHORT),total=total(rows,ROSTER))
                out['windows'][k]=w
            # Actual latest retained label age, not live quote age, and common-cutoff
            # age at receipt. Counts at 5/15/30/60/120/180s are label age only.
            out['latest_candidate_label_age_seconds']={}
            out['common_cutoff_age_seconds']={}
            by_name={r['name']:r for r in out['rest_receipts']}
            for (i,s),x in parsed.items():
                name=f'round_{i}_{s}';a=datetime.fromisoformat(by_name[name]['received_at'])
                out['latest_candidate_label_age_seconds'][name]=(a-max(x)).total_seconds() if x else None
                out['common_cutoff_age_seconds'][name]=(a-cut).total_seconds()
            out['label_age_counts']={}
            for i in (1,2):
                for group,names in [('benchmark',BENCHMARKS),('cohort',COHORT)]:
                    ages=[out['latest_candidate_label_age_seconds'].get(f'round_{i}_{s}') for s in names]
                    out['label_age_counts'][f'round_{i}_{group}']=dict(expected=len(names),missing=sum(a is None for a in ages),
                        within_seconds={str(n):sum(a is not None and 0<=a<=n for a in ages) for n in (5,15,30,60,120,180)})
    return out

def main():
    out=base(utcnow())
    if (os.getenv('BOT2_MOOMOO_REST_COHORT_AUTHORIZED')=='1'
        and os.getenv('GITHUB_REF')=='refs/heads/bot2/read-only-launch-validation'
        and os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('GITHUB_RUN_ATTEMPT')=='1'
        and os.getenv('GITHUB_ACTOR')=='sjar1' and re.fullmatch(r'[0-9]+',os.getenv('GITHUB_RUN_ID',''))
        and int(os.environ['GITHUB_RUN_ID']) not in PREVIOUS_RUNS):
        try:
            appkey=os.environ.pop('MOOMOO_APPKEY_ID');pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise ValueError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            client=CohortREST(appkey,key,provider_quote_only_verified=True);del appkey,key
            # Wall guard complements per-request timeout and preflight budget.
            def timed_out(*_):raise TimeoutError('wall_budget')
            signal.signal(signal.SIGALRM,timed_out);signal.alarm(MAX_WALL)
            try:out=collect(client)
            finally:signal.alarm(0)
        except Exception:out['status']='credential_or_runner_initialization_failed'
    else:out['status']='runner_gate_blocked'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))

if __name__=='__main__':main()
