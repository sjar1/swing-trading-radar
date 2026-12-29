"""One separately authorized Dec29 benchmark-only GET diagnostic. No WebSocket,
subscriptions, history quota consumption, trading or raw market data retention.
Official https://open.moomoo.com/api/quote/realtime/cur-kline .
The latest row can be forming; keep both timestamp hypotheses separate. Two
receipts establish retrospective stability, not execution-grade data/finality.
"""
from collections import Counter
from datetime import date,datetime,time as dt_time,timedelta,timezone
import json
import math
import os
import re
import time
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_moomoo_appkey import QuotePilot,_QuoteRequest,_REQUESTS
from bot2_moomoo_readonly import BENCHMARKS,code,NY,_ms
from bot2_moomoo_pilot_run import quota_receipt,_safe_error

DAY=date(2026,12,29)
OPEN=datetime.combine(DAY,dt_time(9,30),NY).astimezone(timezone.utc)
CLOSE=datetime.combine(DAY,dt_time(16),NY).astimezone(timezone.utc)
M=timedelta(minutes=1)
QUERY='num=370&ktype=1&autype=0&extended_time=0'
NAMES=('subscription_before',*(f'round_{i}_{s}' for i in (1,2) for s in BENCHMARKS),'subscription_after')
ZERO=dict(status='verified',total=300,used=0,remaining=300)
PRICE_TOL=0.0001
SCHEMA='bot2_moomoo_rest_benchmark_pilot_v1'
MORNING=(OPEN,OPEN+55*M)
STREAM=(OPEN+134*M,OPEN+139*M) # 10:44–10:49 Central same-day window

class BenchmarkREST(QuotePilot):
    _minimum_interval_seconds=1.25
    def __init__(self,appkey,key,*,provider_quote_only_verified=False):
        super().__init__(appkey,key,provider_quote_only_verified=provider_quote_only_verified)
        self._requests={n:(_REQUESTS['subscription_quota'] if n.startswith('subscription_') else
          _QuoteRequest('GET',f'/api/v1.0/quote/{code(n.split("_")[-1])}/cur-kline',QUERY)) for n in NAMES}

def utcnow():return datetime.now(timezone.utc)

def _floor(t):return t.replace(second=0,microsecond=0)

def _positive(x):return type(x) in (int,float) and math.isfinite(x) and x>0

def parse_rows(payload,symbol,received):
    """In-memory validated rows; invalid newest, duplicate and no-trade slots
    are never patched with older records. The most recent current-session row
    is excluded under either label convention, even if it looks complete.
    """
    empty=dict(status='unavailable',returned=0,prior_or_extended=0,
        malformed=0,duplicates=0,invalid_value=0,latest_excluded=0,future_excluded=0)
    d=payload.get('data') if isinstance(payload,dict) and type(payload.get('ret_code')) is int and payload['ret_code']==0 else None
    rows=d.get('kline_list') if isinstance(d,dict) else None
    if not isinstance(rows,list) or len(rows)>370:return {},empty
    x=dict(empty,status='diagnostic_only',returned=len(rows));seen={};labels=set()
    for row in rows:
        if not isinstance(row,dict) or row.get('code')!=code(symbol):
            return {},dict(x,status='wrong_symbol_or_row')
        t=_ms(row.get('time_key'))
        if t is None or t.second or t.microsecond:
            x['malformed']+=1;continue
        if not OPEN<=t<=CLOSE:
            # A current endpoint may include previous regular-session rows.
            if t>received: x['future_excluded']+=1
            else:x['prior_or_extended']+=1
            continue
        labels.add(t)
        if t>received:
            x['future_excluded']+=1;continue
        if t in seen:
            seen[t]=None;x['duplicates']+=1;continue
        v=tuple(row.get(k) for k in ('open_price','high_price','low_price','close_price','volume'))
        try:
            good=(row.get('date')==int(DAY.strftime('%Y%m%d')) and all(_positive(q) for q in v)
                and type(v[4]) is int and v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1])
        except (ValueError,OverflowError,TypeError):good=False
        if not good:x['invalid_value']+=1
        seen[t]=v if good else None
    # Remove latest reported label and latest non-future label. A future
    # close-labelled forming row does not allow us to assume the last earlier
    # row is final. This is intentionally conservative and costs at most one
    # additional valid slot; no reconstruction of later missing bars.
    if labels:
        newest=max(labels)
        if newest in seen:seen.pop(newest);x['latest_excluded']+=1
        elif seen:
            seen.pop(max(seen));x['latest_excluded']+=1
    return {t:v for t,v in seen.items() if v is not None},x

def _eq(a,b):return a is not None and b is not None and all(abs(x-y)<=PRICE_TOL for x,y in zip(a[:4],b[:4])) and a[4]==b[4]

def coverage(first,second,start,end,offset):
    n=int((end-start)/M)
    if not OPEN<=start<=end<=CLOSE or (end-start)%M or offset not in (0,1):raise ValueError('invalid window')
    c=Counter();stable=set()
    for i in range(n):
        label=start+(i+offset)*M
        a=first.get(label);b=second.get(label)
        if a is not None:c['round1_valid']+=1
        if b is not None:c['round2_valid']+=1
        if a is None and b is None:c['missing_both']+=1
        elif a is None:c['only_round2']+=1
        elif b is None:c['only_round1']+=1
        elif _eq(a,b):c['stable']+=1;stable.add(i)
        else:c['revised']+=1
    keys=('round1_valid','round2_valid','missing_both','only_round1','only_round2','stable','revised')
    streak=longest=0
    for i in range(n):
        streak=0 if i in stable else streak+1;longest=max(longest,streak)
    return dict(expected=n,**{k:c[k] for k in keys},not_stable=n-c['stable'],
       complete_stable_five_minute_blocks=sum(all(i in stable for i in range(j,j+5)) for j in range(0,n-n%5,5)),
       expected_five_minute_blocks=n//5,longest_not_stable_run=longest)

def union_bounds(n,a,b):
    if not all(type(x) is int for x in (n,a,b)) or min(n,a,b)<0 or max(a,b)>n:raise ValueError('invalid support counts')
    return dict(union_min=max(a,b),union_max=min(n,a+b),increment_min=max(0,b-a),increment_max=min(b,n-a),price_agreement_verified=False)

def _base(start):
    return dict(schema=SCHEMA,mode='READ_ONLY_DATA_DIAGNOSTIC',session=DAY.isoformat(),
        started_at=start.isoformat(),status='not_started',orders_submitted=0,subscriptions_created=0,
        admitted_for_execution=False,final_bar_semantics_verified=False,live_quote_coverage_verified=False,
        rest_max=10,rest_attempted=0,rest_successful=0,rest_receipts=[],bar_query=QUERY,
        historical_raw_retained=False,prior_recovery_run=52566542345)

def collect(client,*,clock=utcnow,monotonic=time.monotonic,sleep=time.sleep):
    start=clock();deadline=monotonic()+240;out=_base(start);parsed={};censuses={};cut=None
    last=start
    def check():
        nonlocal last
        t=clock()
        if not OPEN<=t<CLOSE or t<last or monotonic()>=deadline:raise ValueError('clock_or_window')
        last=t;return t
    def read(name):
        t=check();out['rest_attempted']+=1
        payload=client.read(name);a=check()
        out['rest_successful']+=1;out['rest_receipts'].append(dict(name=name,requested_at=t.isoformat(),received_at=a.isoformat()))
        return payload,a
    try:
        if not OPEN+10*M<=start<CLOSE-5*M:
            out['status']='outside_authorized_window';return out
        p,a=read(NAMES[0]);out['subscription_before']=quota_receipt(p);del p
        if out['subscription_before']!=ZERO:
            out['status']='previous_quota_not_restored';return out
        # Freeze the time denominator BEFORE inspecting any price rows.
        cut=_floor(check())-M
        out['common_cutoff_exclusive']=cut.isoformat()
        for i in (1,2):
            if i==2:
                target=last+M
                while check()<target:sleep(min(2,max(.001,(target-last).total_seconds())))
            for s in BENCHMARKS:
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
            out['windows']={}
            for k,(a,b) in windows.items():
                w=dict(start=a.isoformat(),end=b.isoformat(),modes={})
                for mode,offset in [('open_label',0),('close_label',1)]:
                    rows={s:coverage(parsed.get((1,s),{}),parsed.get((2,s),{}),a,b,offset) for s in BENCHMARKS}
                    totals=Counter()
                    for row in rows.values():
                        totals.update({k:v for k,v in row.items() if k!='longest_not_stable_run'})
                    w['modes'][mode]=dict(benchmarks=rows,total=dict(totals))
                out['windows'][k]=w
            if 'morning_55' in out['windows']:
                # Count-only bounds: actual morning collector measured DIA 20
                # IEX and 55 delayed SIP slots. No individual price pairing.
                out['morning_dia_iex_union_bounds']={mode:union_bounds(55,20,x['benchmarks']['DIA']['stable'])
                    for mode,x in out['windows']['morning_55']['modes'].items()}
            # Label age measured at relevant receipt time, NOT quote age.
            out['latest_candidate_label_age_seconds']={}
            by_name={r['name']:r for r in out['rest_receipts']}
            for (i,s),x in parsed.items():
                name=f'round_{i}_{s}';r=by_name[name]
                a=datetime.fromisoformat(r['received_at'])
                out['latest_candidate_label_age_seconds'][name]=(a-max(x)).total_seconds() if x else None
    return out

def main():
    out=_base(utcnow())
    if (os.getenv('BOT2_MOOMOO_REST_BENCHMARK_AUTHORIZED')=='1'
        and os.getenv('GITHUB_REF')=='refs/heads/bot2/read-only-launch-validation'
        and os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('GITHUB_RUN_ATTEMPT')=='1'
        and os.getenv('GITHUB_ACTOR')=='sjar1' and re.fullmatch(r'[0-9]+',os.getenv('GITHUB_RUN_ID',''))
        and os.getenv('GITHUB_RUN_ID') not in ('52562076716','52566542345')):
        try:
            appkey=os.environ.pop('MOOMOO_APPKEY_ID')
            pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise ValueError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            client=BenchmarkREST(appkey,key,provider_quote_only_verified=True);del appkey,key
            out=collect(client)
        except Exception:out['status']='credential_or_runner_initialization_failed'
    else:out['status']='runner_gate_blocked'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))

if __name__=='__main__':main()
