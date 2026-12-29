"""One bounded Dec29 matched-time data-only freshness diagnostic.
No orders, subscriptions, storage of raw observations, retries or credentials
in output. All candidate interpretations remain diagnostic, never admitted.
"""
from collections import Counter
from datetime import datetime,timedelta,timezone
from math import isfinite
import http.client,json,os,re,signal,ssl,time
from urllib.parse import urlencode
from cryptography.hazmat.primitives.serialization import load_pem_private_key
from bot2_moomoo_rest_cohort_pilot import CohortREST,ROSTER,COHORT,COHORT_HASH,ROSTER_HASH,FROZEN_ARTIFACT,FROZEN_HASH,SNAPSHOT,validate_roster
from bot2_moomoo_rest_benchmark_pilot import DAY,OPEN,CLOSE,M,ZERO,utcnow,_eq
from bot2_moomoo_readonly import BENCHMARKS,code,_ms
from bot2_moomoo_pilot_run import quota_receipt
from bot2_moomoo_appkey import PilotError

SCHEMA='bot2_moomoo_matched_freshness_v1'
PRIOR_RUNS=(52562076716,52566542345,52572596598,52575203972)
ALPACA_NAMES=('quote_pre','quote_1','iex_1','quote_2','iex_2','sip_mature')
DELAYS=(0,2,5,15,30,60)
MAX_WALL=1320
PRICE_TOL=.0001
MAX_BYTES=2*1024*1024

def positive(x):return type(x) in (int,float) and isfinite(x) and x>0
def stamp(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    if t.utcoffset() is None:raise ValueError('naive timestamp')
    return t.astimezone(timezone.utc)
def iso(t):return t.isoformat()
def five_cut(t):
    # Predetermined next boundary at least ten seconds after quota gate.
    q=t+timedelta(seconds=10);n=int((q-OPEN).total_seconds()//300)+1
    return OPEN+n*5*M

def val(row,keys,volume):
    v=tuple(row.get(k) for k in keys)+(row.get(volume),)
    if all(map(positive,v)) and type(v[4]) is int and v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1]:return v
    return None

def mm_rows(payload,symbol,received):
    """Do not drop newest automatically; assess it as retrospective candidate.
    Reject invalid/future/duplicate labels; never fill missing slots.
    """
    d=payload.get('data') if isinstance(payload,dict) and payload.get('ret_code')==0 else None
    rows=d.get('kline_list') if isinstance(d,dict) else None
    if not isinstance(rows,list) or len(rows)>370:raise ValueError('moomoo_shape')
    by={};c=Counter()
    for r in rows:
        if not isinstance(r,dict) or r.get('code')!=code(symbol):raise ValueError('moomoo_foreign_symbol')
        t=_ms(r.get('time_key'))
        if t is None or t.second or t.microsecond:raise ValueError('moomoo_invalid_label')
        if not OPEN<=t<=CLOSE:c['outside']+=1;continue
        if t>received:c['future']+=1;continue
        if t in by:by[t]=None;c['duplicate']+=1;continue
        v=val(r,('open_price','high_price','low_price','close_price'),'volume') if r.get('date')==int(DAY.strftime('%Y%m%d')) else None
        by[t]=v
        if v is None:c['invalid']+=1
    return by,dict(returned=len(rows),**{k:c[k] for k in ('outside','future','duplicate','invalid')})

def alp_bars(payload,cut):
    if not isinstance(payload,dict) or payload.get('next_page_token') not in (None,''):raise ValueError('alpaca_pagination_or_shape')
    rows=payload.get('bars')
    if not isinstance(rows,dict) or set(rows)-set(ROSTER):raise ValueError('alpaca_shape')
    out={}
    for s in ROSTER:
        y=rows.get(s,[])
        if not isinstance(y,list) or len(y)>22:raise ValueError('alpaca_row_count')
        by={}
        for r in y:
            if not isinstance(r,dict):raise ValueError('alpaca_row')
            t=stamp(r['t'])
            if t.second or t.microsecond or not cut-22*M<=t<cut:raise ValueError('alpaca_time')
            by[t]=None if t in by else val(r,('o','h','l','c'),'v')
        out[s]=by
    return out

def alp_quotes(payload,received):
    rows=payload.get('quotes') if isinstance(payload,dict) else None
    if not isinstance(rows,dict) or set(rows)-set(ROSTER):raise ValueError('alpaca_quote_shape')
    out={}
    for s,r in rows.items():
        if not isinstance(r,dict):raise ValueError('alpaca_quote_row')
        try:t=stamp(r['t'])
        except (KeyError,TypeError,ValueError,AttributeError):continue
        if OPEN<=t<=received and positive(r.get('bp')) and positive(r.get('ap')) and r['bp']<r['ap']:
            out[s]=t
    return out

class AlpacaRead:
    """Fixed data hostname/GET allowlist. No broker endpoint, redirect or retry."""
    def __init__(self,key,secret):
        if not all(isinstance(x,str) and re.fullmatch(r'[!-~]{1,256}',x) for x in (key,secret)):raise ValueError('invalid_data_credential')
        self.key=key;self.secret=secret;self.used=set();self.blocked=False
    def read(self,name,cut):
        if name not in ALPACA_NAMES or name in self.used or self.blocked:raise PilotError('alpaca_request_blocked')
        self.used.add(name)
        params=dict(symbols=','.join(ROSTER),feed='iex')
        if name.startswith('quote'):path='/v2/stocks/quotes/latest'
        else:
            path='/v2/stocks/bars'
            params.update(timeframe='1Min',start=iso(cut-22*M),end=iso(cut-M),limit=1000,adjustment='raw')
            if name=='sip_mature':params['feed']='sip'
        conn=None
        try:
            conn=http.client.HTTPSConnection('data.alpaca.markets',timeout=15,context=ssl.create_default_context())
            conn.request('GET',path+'?'+urlencode(params),headers={'APCA-API-KEY-ID':self.key,'APCA-API-SECRET-KEY':self.secret,'Accept':'application/json'})
            rsp=conn.getresponse()
            if rsp.status!=200:raise PilotError('alpaca_http_'+str(rsp.status))
            raw=rsp.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise PilotError('alpaca_response_too_large')
            p=json.loads(raw)
            if not isinstance(p,dict):raise PilotError('alpaca_shape')
            return p
        except PilotError:self.blocked=True;raise
        except Exception:self.blocked=True;raise PilotError('alpaca_transport_or_protocol') from None
        finally:
            if conn is not None:
                try:conn.close()
                except Exception:pass

def compare_price(a,b):
    if a is None and b is None:return 'both_missing'
    if a is None:return 'reference_only'
    if b is None:return 'moomoo_only'
    return 'agree' if all(abs(x-y)<=PRICE_TOL for x,y in zip(a[:4],b[:4])) else 'different'

def analyze(cut,mm,alp,quotes):
    """Receipt-time aligned candidates vs conservative previous label.
    Newest-row stability is established only later; not an as-of finality claim.
    """
    result={}
    for mode,offset in [('open_label',0),('close_label',1)]:
        rows={}
        for s in ROSTER:
            first=mm.get((1,s));later=mm.get((2,s))
            a=first[2] if first else {};b=later[2] if later else {}
            label=cut-M+offset*M
            p=a.get(label);q=b.get(label)
            newest=max(a) if a else None
            stable=_eq(p,q)
            if p is None:state='missing_first'
            elif q is None:state='missing_later'
            elif not stable:state='revised'
            else:state='stable'
            actual=first[1] if first else None
            requested=first[0] if first else None
            safe_start=requested is not None and requested>=cut
            delay=(actual-cut).total_seconds() if actual else None
            iex1=alp.get('iex_1');iex2=alp.get('iex_2');sip=alp.get('sip_mature')
            def ref(x,t):return x[2].get(s,{}).get(t) if x else None
            slots=[cut-i*M for i in range(22,0,-1)]
            def stable_slot(t):return _eq(a.get(t+offset*M),b.get(t+offset*M))
            pairs=Counter(compare_price(a.get(t+offset*M),ref(sip,t)) for t in slots) if sip else Counter()
            pairi=Counter(compare_price(a.get(t+offset*M),ref(iex2,t)) for t in slots) if iex2 else Counter()
            # Real decision time needs actual fresh independently timestamped IEX quote.
            # Compare 0/2/5s primary and 15/30/60s diagnostics. No cross-provider volume merging.
            timing={}
            for delta in DELAYS:
                when=cut+timedelta(seconds=delta)
                available=bool(p is not None and safe_start and actual<=when)
                previous_filter=available and newest!=label
                quote_candidates=[qs[2].get(s) for qs in quotes.values() if qs[1]<=when and qs[2].get(s) is not None and qs[2][s]<=when]
                qa=(when-max(quote_candidates)).total_seconds() if quote_candidates else None
                iex_available=bool(iex1 and iex1[0]>=cut and iex1[1]<=when and ref(iex1,cut-M) is not None)
                timing[str(delta)]=dict(candidate_available=available,previous_filter_available=previous_filter,
                    later_stable_candidate=available and stable,iex_minute_available=iex_available,
                    quote_within_2s=qa is not None and 0<=qa<=2,quote_within_5s=qa is not None and 0<=qa<=5,
                    stable_candidate_and_quote_5s=available and stable and qa is not None and 0<=qa<=5)
            rows[s]=dict(state=state,newest_is_target=newest==label if newest is not None else None,
                first_receipt_after_cut_seconds=delay,first_label_age_seconds=(actual-label).total_seconds() if p is not None and actual else None,
                stable_latest5=sum(stable_slot(t) for t in slots[-5:]),stable_latest22=sum(stable_slot(t) for t in slots),
                first_target_vs_iex=compare_price(p,ref(iex2,cut-M)) if iex2 else 'unavailable',
                first_target_vs_mature_sip=compare_price(p,ref(sip,cut-M)) if sip else 'unavailable',
                first_22_vs_mature_sip={k:pairs[k] for k in ('agree','different','moomoo_only','reference_only','both_missing')} if sip else None,
                first_22_vs_iex={k:pairi[k] for k in ('agree','different','moomoo_only','reference_only','both_missing')} if iex2 else None,
                delays=timing)
        groups={}
        for g,names in [('benchmarks',BENCHMARKS),('cohort',COHORT),('all',ROSTER)]:
            z=[rows[s] for s in names];group=dict(expected=len(z),states=dict(Counter(x['state'] for x in z)),
                newest_is_target=sum(x['newest_is_target'] is True for x in z),
                complete_stable5=sum(x['stable_latest5']==5 for x in z),complete_stable22=sum(x['stable_latest22']==22 for x in z),
                target_vs_mature_sip=dict(Counter(x['first_target_vs_mature_sip'] for x in z)),
                target_vs_iex=dict(Counter(x['first_target_vs_iex'] for x in z)),
                delays={str(d):{k:sum(x['delays'][str(d)][k] for x in z) for k in next(iter(z))['delays'][str(d)]} for d in DELAYS})
            groups[g]=group
        result[mode]=dict(symbols=rows,groups=groups)
    return result

def base(start):
    return dict(schema=SCHEMA,session=DAY.isoformat(),status='not_started',started_at=iso(start),
        mode='READ_ONLY_DATA_DIAGNOSTIC',orders_submitted=0,subscriptions_created=0,admitted_for_execution=False,
        final_bar_semantics_verified=False,live_execution_verified=False,raw_retained=False,
        frozen_artifact=FROZEN_ARTIFACT,frozen_archive_sha256=FROZEN_HASH,snapshot_id=SNAPSHOT,
        original_cohort_sha256=COHORT_HASH,roster_sha256=ROSTER_HASH,roster_size=30,
        prior_runs=list(PRIOR_RUNS),moomoo_max=62,alpaca_max=6,moomoo_attempted=0,alpaca_attempted=0,receipts=[])

def collect(mclient,aclient,*,clock=utcnow,monotonic=time.monotonic,sleep=time.sleep):
    validate_roster();start=clock();deadline=monotonic()+MAX_WALL
    out=base(start);last=start;cut=None;mm={};alp={};quotes={}
    def check():
        nonlocal last
        t=clock()
        if not OPEN<=t<CLOSE or t<last or monotonic()>=deadline:raise ValueError('clock_or_wall')
        last=t;return t
    def wait(t):
        while check()<t:sleep(min(2,max(.001,(t-last).total_seconds())))
    def get(provider,name):
        t=check()
        if deadline-monotonic()<16:raise ValueError('wall_budget')
        out[provider+'_attempted']+=1
        p=mclient.read(name) if provider=='moomoo' else aclient.read(name,cut)
        a=check();out['receipts'].append(dict(provider=provider,name=name,requested_at=iso(t),received_at=iso(a)))
        return t,a,p
    def get_alp(name):
        t,a,p=get('alpaca',name)
        if name.startswith('quote'):quotes[name]=(t,a,alp_quotes(p,a))
        else:alp[name]=(t,a,alp_bars(p,cut))
    def get_mm(i,s):
        t,a,p=get('moomoo',f'round_{i}_{s}')
        d,c=mm_rows(p,s,a);mm[i,s]=(t,a,d)
        out.setdefault('row_census',{})[f'round_{i}_{s}']=c
    try:
        if not OPEN+22*M<=start<CLOSE-22*M:
            out['status']='outside_authorized_window';return out
        _,_,p=get('moomoo','subscription_before')
        out['subscription_before']=quota_receipt(p);del p
        if out['subscription_before']!=ZERO:out['status']='quota_not_zero';return out
        cut=five_cut(check());out['decision_cutoff']=iso(cut)
        if cut+17*M>=CLOSE:raise ValueError('insufficient_session_window')
        wait(cut-timedelta(seconds=4));get_alp('quote_pre')
        wait(cut)
        for i in (1,2):
            if i==2:wait(last+M)
            get_mm(i,ROSTER[0]);get_alp(f'quote_{i}')
            for s in ROSTER[1:4]:get_mm(i,s)
            get_alp(f'iex_{i}')
            for s in ROSTER[4:]:get_mm(i,s)
        _,_,p=get('moomoo','subscription_after');out['subscription_after']=quota_receipt(p);del p
        if out['subscription_after']!=ZERO:out['status']='post_quota_unverified';return out
        # Independent reference unavailable until this very interval is mature.
        wait(cut+16*M);get_alp('sip_mature')
        out['status']='completed_diagnostic_only'
    except PilotError as e:
        out['status']='stopped_or_unavailable';out['reason']=str(e) if re.fullmatch(r'(alpaca_http_\d{3}|http_\d{3}|alpaca_transport_or_protocol|transport_or_protocol_error|provider_business_error|malformed_business_response|response_too_large|alpaca_response_too_large|alpaca_shape|alpaca_request_blocked|pilot_stopped|duplicate_request_blocked)',str(e)) else 'provider_error'
    except Exception:
        out['status']='stopped_or_unavailable';out['reason']='invalid_receipt_or_clock'
    finally:
        out['finished_at']=iso(clock())
        if cut is not None:
            out['results']=analyze(cut,mm,alp,quotes)
            out['quote_receipts']={n:dict(valid=len(x[2]),requested_at=iso(x[0]),received_at=iso(x[1]),
                within_2s=sum(0<=(x[1]-t).total_seconds()<=2 for t in x[2].values()),
                within_5s=sum(0<=(x[1]-t).total_seconds()<=5 for t in x[2].values())) for n,x in quotes.items()}
            out['reference_counts']={n:sum(v is not None for rows in x[2].values() for v in rows.values()) for n,x in alp.items()}
    return out

def main():
    out=base(utcnow())
    if (os.getenv('BOT2_MOOMOO_MATCHED_FRESHNESS_AUTHORIZED')=='1' and os.getenv('INTRADAY_PAPER_ORDERS')=='0'
        and os.getenv('GITHUB_REF')=='refs/heads/bot2/read-only-launch-validation' and os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch'
        and os.getenv('GITHUB_RUN_ATTEMPT')=='1' and os.getenv('GITHUB_ACTOR')=='sjar1'
        and re.fullmatch(r'[0-9]+',os.getenv('GITHUB_RUN_ID','')) and int(os.environ['GITHUB_RUN_ID']) not in PRIOR_RUNS):
        try:
            appkey=os.environ.pop('MOOMOO_APPKEY_ID');pem=os.environ.pop('MOOMOO_ED25519_PRIVATE_KEY')
            if not re.fullmatch(r'[a-fA-F0-9]{32}',appkey):raise ValueError('invalid_credential')
            key=load_pem_private_key(pem.encode('ascii'),password=None);del pem
            mm=CohortREST(appkey,key,provider_quote_only_verified=True);del appkey,key
            al=AlpacaRead(os.environ.pop('ALPACA_INTRADAY_API_KEY'),os.environ.pop('ALPACA_INTRADAY_API_SECRET'))
            def timeout(*_):raise TimeoutError('wall_budget')
            signal.signal(signal.SIGALRM,timeout);signal.alarm(MAX_WALL)
            try:out=collect(mm,al)
            finally:signal.alarm(0)
        except Exception:out['status']='credential_or_runner_initialization_failed'
    else:out['status']='runner_gate_blocked'
    print(json.dumps(out,separators=(',',':'),allow_nan=False))
if __name__=='__main__':main()
