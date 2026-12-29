"""Offline challenger: exact same-source second K-lines to completed minutes.

Moomoo official Current K-Line supports ktype 101 (1s), 105 (5s), 1 (1m).
https://open.moomoo.com/api/quote/realtime/cur-kline
This module is not an API client or strategy admission gate. Do not infer
entitlement, finality, real-time availability or price agreement from docs.
"""
from datetime import datetime,timedelta
from math import isfinite
from bot2_moomoo_readonly import code,_ms,NY
from bot2_crossfeed_asof import _dt,PRICE_TOL,M

INTERVALS={1:101,5:105}
MAX_ROWS=370

def _positive(v):return type(v) in (int,float) and isfinite(v) and v>0

def _value(r):
    v=tuple(r.get(k) for k in ('open_price','high_price','low_price','close_price','volume'))
    return v if all(map(_positive,v)) and type(v[4]) is int and v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1] else None

def _parse(payload,symbol,opening,closing,requested,received,seconds):
    o,c,s,a=map(_dt,(opening,closing,requested,received))
    if seconds not in INTERVALS or c-o!=390*M or not o<=s<=a<=c:raise ValueError('invalid receipt or interval')
    d=payload.get('data') if isinstance(payload,dict) and type(payload.get('ret_code')) is int and payload['ret_code']==0 else None
    rows=d.get('kline_list') if isinstance(d,dict) else None
    if not isinstance(rows,list) or len(rows)>MAX_ROWS:raise ValueError('unavailable second K-line')
    out={};day=int(o.astimezone(NY).strftime('%Y%m%d'))
    for r in rows:
        if not isinstance(r,dict) or r.get('code')!=code(symbol):raise ValueError('foreign second K-line row')
        t=_ms(r.get('time_key'))
        if t is None or t.microsecond or t.second%seconds:raise ValueError('invalid second label')
        if not o<=t<=c or t>a:continue
        out[t]=None if t in out or r.get('date')!=day else _value(r)
    return out,s,a

def _same(p,q):
    return p is not None and q is not None and all(abs(a-b)<=PRICE_TOL for a,b in zip(p[:4],q[:4],strict=True)) and p[4]==q[4]

def _minute(rows,begin,seconds,mode,requested,received,decision,drop_newest):
    dt=timedelta(seconds=seconds);offset=1 if mode=='close' else 0
    labels=tuple(begin+(i+offset)*dt for i in range(60//seconds))
    newest=max(rows) if rows else None
    # A request made before a subinterval's end cannot attest the closed interval,
    # even if a late response contained updated prices. No future receipt.
    values=[]
    for i,t in enumerate(labels):
        end=begin+(i+1)*dt
        v=rows.get(t) if requested>=end and received<=decision and (not drop_newest or t!=newest) else None
        values.append(v)
    valid=sum(x is not None for x in values)
    if valid!=len(labels):return None,valid
    return (values[0][0],max(x[1] for x in values),min(x[2] for x in values),values[-1][3],sum(x[4] for x in values)),valid

def compare(first,later,*,symbol,opening,closing,minute_end,decision,seconds,native_later=None):
    """Only aggregate diagnostics. No generated minute is returned or traded.

    first/later = (payload, requested_at, received_at); native_later = existing
    independently matched same-provider minute OHLCV (optional). A later
    observation cannot make earlier data available. Latest retained candidate
    may be stable in hindsight, not proven final at first receipt.
    """
    o,c,e,d=map(_dt,(opening,closing,minute_end,decision))
    if not o<e<=d<=c or e.second or e.microsecond:raise ValueError('invalid decision boundary')
    if native_later is not None and (not isinstance(native_later,(list,tuple)) or len(native_later)!=5
        or not all(map(_positive,native_later)) or type(native_later[4]) is not int
        or not native_later[2]<=min(native_later[0],native_later[3])<=max(native_later[0],native_later[3])<=native_later[1]):
        raise ValueError('invalid same-provider minute')
    x,xs,xa=_parse(first[0],symbol,o,c,first[1],first[2],seconds)
    y,ys,ya=_parse(later[0],symbol,o,c,later[1],later[2],seconds)
    if ys<xa+M or ya<ys:raise ValueError('non-independent later observation')
    out={}
    for mode in ('open','close'):
        for drop in (True,False):
            p,n=_minute(x,e-M,seconds,mode,xs,xa,d,drop)
            q,m=_minute(y,e-M,seconds,mode,ys,ya,ya,drop)
            stable=_same(p,q)
            out[f'{mode}_'+('exclude_newest' if drop else 'inspect_newest')]=dict(expected_subbars=60//seconds,
                first_known_valid=n,later_valid=m,first_complete=p is not None,later_complete=q is not None,
                same_source_stable=stable,native_reference_available=native_later is not None,
                first_matches_native=_same(p,native_later) if native_later is not None and p is not None else None,
                revised=bool(p is not None and q is not None and not stable))
    return dict(symbol=symbol,interval_seconds=seconds,documented_ktype=INTERVALS[seconds],
        minute_end=e.isoformat(),decision=d.isoformat(),first_receipt=xa.isoformat(),later_receipt=ya.isoformat(),
        receipt_lag_seconds=(xa-e).total_seconds(),cases=out,source='moomoo_current_second_kline',
        orders_submitted=0,accessed_network=False,final_bar_semantics_verified=False,admitted_for_execution=False,
        prior_session_validation=False,volumes_mixed=False)
