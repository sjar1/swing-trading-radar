"""Offline prior-ranked batch price freshness screen, not BBO or minute data.

Provider's stock-quote is read-only POST and returns regular quote data_time
(unlike market-snapshot update_time, which may reflect other sessions).
https://open.moomoo.com/api/quote/realtime/stock-quote
No provider requests, no trading admission and no changes to fixed 500 control.
"""
from collections import Counter
from math import isfinite
from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import BENCHMARKS,code,_ms,NY
from bot2_ranked_data_challenger import _validate_plan,digest,TARGET,INITIAL

THRESHOLDS=(2,5,15,30)
STATUS='timestamped_regular_price_context'

def _positive(v):return type(v) in (int,float) and isfinite(v) and v>0

def batch_plan(plan):
    names,o,c=_validate_plan(plan)
    if len(names)<TARGET:raise ValueError('insufficient prior-eligible universe')
    head=names[:INITIAL]+BENCHMARKS
    reserve=names[INITIAL:]
    if len(head)>400 or len(reserve)>400:raise ValueError('batch limit')
    return (head,reserve)

def request_spec(names):
    names=tuple(names)
    if not 1<=len(names)<=400 or len(set(names))!=len(names):raise ValueError('batch scope')
    return dict(method='POST',path='/api/v1.0/quote/stock-quote',body={'code_list':[code(s) for s in names]},
        provider_scope='quote:read',network_calls=0,admitted_for_execution=False)

def read_context(payload,names,opening,closing,requested,received,cutoff):
    """Only timestamps and quality classifications escape. No executable quote."""
    o,c,s,a,t=map(timestamp,(opening,closing,requested,received,cutoff))
    names=tuple(names);codes={code(v):v for v in names}
    if not 1<=len(names)<=400 or len(codes)!=len(names) or not o<=s<=a<=t<c:raise ValueError('late or invalid receipt')
    d=payload.get('data') if isinstance(payload,dict) and type(payload.get('ret_code')) is int and payload['ret_code']==0 else None
    rows=d.get('quote_list') if isinstance(d,dict) else None
    skip=payload.get('skipped',[]) if isinstance(payload,dict) else None
    if not isinstance(rows,list) or not isinstance(skip,list) or len(rows)>len(names) or len(skip)>len(names):raise ValueError('unavailable batch')
    seen={};ages={}
    def symbol(r):
        if not isinstance(r,dict) or r.get('code') not in codes:raise ValueError('foreign symbol')
        return codes[r['code']]
    for r in skip:
        name=symbol(r)
        if name in seen:raise ValueError('duplicate skipped symbol')
        reason=r.get('reason')
        if reason not in ('permission_denied','unsupported','invalid_symbol'):raise ValueError('unknown skip')
        seen[name]='skipped_'+reason
    for r in rows:
        name=symbol(r)
        if name in seen:raise ValueError('duplicate or skipped-returned symbol')
        at=_ms(r.get('data_time'))
        if at is None:status='missing_regular_timestamp'
        elif not o<=at<=a or r.get('data_date')!=o.astimezone(NY).date().isoformat():status='outside_regular_or_future'
        elif r.get('sec_status')!='NORMAL' or r.get('suspension') is not False:status='non_normal_or_suspended'
        elif not (all(_positive(r.get(k)) for k in ('open_price','high_price','low_price','last_price'))
            and r['low_price']<=min(r['open_price'],r['last_price'])<=max(r['open_price'],r['last_price'])<=r['high_price']
            and type(r.get('volume')) is int and r['volume']>0):status='unverified_regular_price_or_trade'
        else:
            ages[name]=(t-at).total_seconds();status=STATUS
        seen[name]=status
    return dict(statuses={n:seen.get(n,'missing_response') for n in names},ages=ages,
                requested=len(names),observed=len(rows),receipt_lag_seconds=(t-a).total_seconds(),
                independently_timed_bbo=0,minute_bars=0,admitted_for_execution=False)

def select(plan,receipts,cutoff,*,threshold=5):
    """Preopen ranking, no outcome replacement. Recheck all batches at one
    cutoff; never count a first batch using its earlier receipt-time age.
    """
    if threshold not in THRESHOLDS:raise ValueError('unsupported age threshold')
    eligible,o,c=_validate_plan(plan);batches=batch_plan(plan);t=timestamp(cutoff)
    if not o<t<c or len(receipts) not in (1,2) or len(receipts)==2 and not batches[1]:raise ValueError('bounded receipt set')
    statuses={};ages={};last=None
    for i,r in enumerate(receipts):
        if tuple(r['names'])!=batches[i]:raise ValueError('prior roster changed')
        s,a=map(timestamp,(r['requested_at'],r['received_at']))
        if last is not None and s<last:raise ValueError('out-of-order batch')
        last=a
        q=read_context(r['payload'],batches[i],o,c,s,a,t);statuses.update(q['statuses']);ages.update(q['ages'])
    selected=tuple(n for n in eligible if ages.get(n,float('inf'))<=threshold)[:TARGET]
    by_age={str(a):sum(ages.get(n,float('inf'))<=a for n in eligible) for a in THRESHOLDS}
    benchmarks={str(a):sum(ages.get(n,float('inf'))<=a for n in BENCHMARKS) for a in THRESHOLDS}
    return dict(version='bot2_regular_quote_pool_v1',snapshot_id=plan['snapshot_id'],cutoff=t.isoformat(),
        target=TARGET,threshold_seconds=threshold,selected_count=len(selected),selected_sha256=digest(selected),
        selected_from_reserve=sum(n in batches[1] for n in selected),shortfall=TARGET-len(selected),
        eligible=len(eligible),unverified_or_ineligible=500-len(eligible),eligible_age_counts=by_age,
        benchmark_age_counts=benchmarks,eligible_status_counts=dict(Counter(statuses.get(n,'unrequested') for n in eligible)),
        need_reserve=len(receipts)==1 and len(selected)<TARGET and bool(batches[1]),network_calls=0,
        independently_timed_bbo=0,minute_bars=0,admitted_for_execution=False)
