"""Offline candidate Finnhub trade-message diagnostic, no authenticated access.

Documented trade stream: https://finnhub.io/docs/api#websocket-trades
The message offers timestamp/price/size/conditions, not a proved venue or
trade-ID/correction/finality contract. Count last reported trade endpoint
support only; never reconstruct bars, copy volume, or label this as eligible.
"""
from collections import Counter, defaultdict
from datetime import datetime,timezone,timedelta
from math import isfinite
from bot2_crossfeed_asof import _dt, _window, _index, _at, M, DELAYS, PRICE_TOL
from bot2_moomoo_readonly import BENCHMARKS

MAX_MESSAGES=100000
MAX_TICKS=200000


def _positive(x):
    return type(x) in (int,float) and isfinite(x) and x>0


def _timestamp(x):
    if type(x) is not int or not 10**12<=x<10**13:raise ValueError('invalid trade millisecond time')
    return datetime.fromtimestamp(x/1000,tz=timezone.utc)


def audit(messages, intervals, records, opening, closing, audit_at, decisions):
    """In-memory only, four benchmarks, actual received timestamps and spans.

    Intervals are independent transport/subscription attestations; a minute
    spanning a disconnect is unavailable. Unknown trade-condition semantics
    prevent any claim of price-updating eligibility; all reported tick support
    is explicitly separate from the reference bar and execution.
    """
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(d<o+25*M for d in ds):raise ValueError('original decision history required')
    if not isinstance(intervals,(list,tuple)) or len(intervals)>20:raise ValueError('unbounded transport')
    spans=[]
    for s,e in intervals:
        s,e=_dt(s),_dt(e)
        if not o<=s<e<=min(a,c) or (spans and s<spans[-1][1]):raise ValueError('invalid transport interval')
        spans.append((s,e))
    if not isinstance(messages,(tuple,list)) or len(messages)>MAX_MESSAGES:raise ValueError('unbounded messages')
    idx=defaultdict(list); cnt=Counter(); total=0; last=o
    for message in messages:
        if not isinstance(message,dict):raise ValueError('invalid message')
        t=_dt(message['received_at']); p=message['payload']
        if not last<=t<=a or not isinstance(p,dict):raise ValueError('invalid reception chronology')
        last=t
        if p.get('type')=='ping':cnt['ping']+=1;continue
        if p.get('type')!='trade' or not isinstance(p.get('data'),list):
            raise ValueError('unexpected or failed trade stream message')
        total+=len(p['data'])
        if total>MAX_TICKS:raise ValueError('tick budget exceeded')
        span=next(((s,e) for s,e in spans if s<=t<e),None)
        for r in p['data']:
            if not isinstance(r,dict) or r.get('s') not in BENCHMARKS:raise ValueError('foreign stream symbol')
            event=_timestamp(r['t'])
            if event>t:raise ValueError('future exchange time')
            if not span or not span[0]<=event<=t<span[1] or not o<=event<c:
                cnt['outside_attested_transport']+=1;continue
            cond=r.get('c')
            if not _positive(r.get('p')) or not _positive(r.get('v')):
                cnt['invalid_or_non_trade']+=1;continue
            cnt['condition_codes_present' if isinstance(cond,list) and bool(cond) else 'condition_codes_unknown']+=1
            start=event.replace(second=0,microsecond=0)
            idx[span,r['s'],start].append((event,t,r['p']))
    ref_idx,_=_index(records,set(BENCHMARKS),o,c,a)

    def endpoint(sym,start,cut):
        end=start+M
        # Same attested transport spans covering the entire minute and cutoff.
        # A cutoff exactly at span end is allowed only for inputs strictly before it.
        span=next(((s,e) for s,e in spans if s<=start<end<=cut<=e),None)
        if span is None:return 'transport_gap',None
        vals=[r for r in idx[span,sym,start] if r[1]<cut]
        if not vals:return 'no_reported_trade',None
        ts=max(r[0] for r in vals); prices={r[2] for r in vals if r[0]==ts}
        if len(prices)!=1:return 'ambiguous_latest_trade',None
        return 'reported_tick_only',next(iter(prices))

    result=[]
    for d in ds:
        row=dict(decision=d.isoformat(),delays={})
        for lag in DELAYS:
            cut=d+timedelta(seconds=lag)
            if cut>min(a,c):
                row['delays'][str(lag)]={'status':'unavailable_cutoff_not_observed'};continue
            out={}
            for sym in BENCHMARKS:
                r=[endpoint(sym,start,cut) for start in (d-16*M,d-M)]
                i=[_at(ref_idx,'iex',sym,start,'open',cut)[1] for start in (d-16*M,d-M)]
                mature=a>=d+20*M
                p=[_at(ref_idx,'sip',sym,start,'open',a)[1] for start in (d-16*M,d-M)] if mature else [None,None]
                tp=[r[0][1],r[1][1]]
                def compare(x,y):
                    return 'unknown' if x is None or y is None else 'agree' if abs(x-y[3])<=PRICE_TOL else 'disagree'
                def signs(x,y):
                    return 'unknown' if any(v is None for v in x+y) else 'agree' if ((x[1]>x[0])-(x[1]<x[0]))==((y[1]>y[0])-(y[1]<y[0])) else 'disagree'
                pp=[v[3] if v is not None else None for v in p]
                ii=[v[3] if v is not None else None for v in i]
                out[sym]=dict(endpoint_status=[v[0] for v in r],
                    reported_tick_pair=all(x is not None for x in tp),iex_pair=all(x is not None for x in i),
                    delayed_reference_mature=mature,delayed_reference_pair=all(x is not None for x in p),
                    iex_close_comparison=[compare(v,w) for v,w in zip(tp,i)],
                    delayed_reference_close_comparison=[compare(v,w) for v,w in zip(tp,p)],
                    iex_direction_comparison=signs(tp,ii),delayed_reference_direction_comparison=signs(tp,pp))
            row['delays'][str(lag)]=dict(status='reported_ticks_only',symbols=out)
        result.append(row)
    return dict(schema='bot2_candidate_third_source_tick_v1',provider='finnhub',
                checked_messages=len(messages),reported_tick_counts=dict(cnt),decisions=result,
                venue_coverage_verified=False,price_updating_conditions_verified=False,
                bar_coverage_verified=False,volume_merged=False,live_execution_admitted=False,
                orders_submitted=0)
