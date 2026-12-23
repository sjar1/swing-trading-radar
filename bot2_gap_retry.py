"""Bounded same-feed single-symbol retry, diagnostic only.

Never substitute SIP for IEX, forward-fill or override provider observations.
Raw retry rows stay in memory; only aggregate counters leave the runner.
"""
from collections import Counter
import time
from urllib.parse import urlencode
import bot2_expansion as x

M=x.M
P=tuple(x.r.PROXIES)
MAX_PER_EQUITY_GROUP=3
MAX_REQUESTS=len(P)+2*MAX_PER_EQUITY_GROUP
WALL_BUDGET_SECONDS=35
FIELDS=('o','h','l','c','v')


def direct_minute(start,cutoff,feed,symbols):
    if feed not in ('iex','sip') or len(symbols)!=1:
        raise ValueError('Expected one same-feed symbol')
    symbol=symbols[0]
    params=dict(symbols=symbol,timeframe='1Min',start=start.isoformat(),
                end=cutoff.isoformat(),feed=feed,adjustment='raw',limit=10000)
    # The basic GET guard is installed by capture(). No retry/backoff or
    # pagination: at most 390 bars fit the single response.
    time.sleep(.55)
    payload=x.r.api(x.e.DATA,'/v2/stocks/bars?'+urlencode(params))
    if payload.get('next_page_token') or 'bars' not in payload:
        raise ValueError('Truncated single-symbol response')
    grouped=payload['bars'] or {}
    if not isinstance(grouped,dict) or set(grouped)-{symbol}:
        raise ValueError('Unexpected single-symbol response')
    rows={}
    for b in grouped.get(symbol,[]):
        t=x.parse(b['t']).astimezone(x.e.NY)
        if not start<=t<=cutoff or (t-start)%M or t in rows:
            raise ValueError('Invalid single-symbol timestamp')
        rows[t]=b
    return {symbol:rows}


def retry(names,cohort,minute,start,cutoff,feed,get=None,clock=time.monotonic):
    if (feed not in ('iex','sip') or len(set(names))!=len(names)
            or len(set(cohort))!=len(cohort) or not set(cohort)<=set(names)
            or set(names)&set(P) or set(minute)!=set(names)|set(P)
            or start>cutoff or (cutoff-start)%M or cutoff-start>=390*M):
        raise ValueError('Invalid retry population or window')
    if get is None:get=direct_minute
    expected={start+i*M for i in range(int((cutoff-start)/M)+1)}
    for rows in minute.values():
        if not set(rows)<=expected:raise ValueError('Unaligned original bars')
    def gaps(s):
        return sum(t not in minute[s] or not x.valid(minute[s][t]) for t in expected)
    def selected(group):
        return sorted((s for s in group if gaps(s)),key=lambda s:(-gaps(s),s))[:MAX_PER_EQUITY_GROUP]
    labels={'benchmarks':[s for s in P if gaps(s)],
            'quality_cohort':selected(cohort),
            'other_universe':selected(set(names)-set(cohort))}
    labels['benchmarks'].sort(key=lambda s:(s!='DIA',s))
    start_clock=clock();results={};benchmarks={};requests=0
    for label,symbols in labels.items():
        counters=Counter();statuses=Counter()
        for s in symbols:
            original=minute[s]; before=gaps(s)
            counters['selected_original_missing_or_invalid']+=before
            if clock()-start_clock>=WALL_BUDGET_SECONDS:
                statuses['budget_skipped']+=1;continue
            requests+=1
            try:
                response=get(start,cutoff,feed,[s])
                if set(response)!={s} or not set(response[s])<=expected:
                    raise ValueError('Invalid retry response population')
                rows=response[s]
                count=Counter()
                for stamp in expected:
                    a,b=original.get(stamp),rows.get(stamp)
                    av=a is not None and x.valid(a);bv=b is not None and x.valid(b)
                    if not av and bv:count['valid_retry_for_gap']+=1
                    elif av and not bv:count['lost_valid']+=1
                    elif av and bv:
                        count['identical_valid' if all(a[k]==b[k] for k in FIELDS) else 'revised_valid']+=1
                    else:count['still_missing_or_invalid']+=1
                    if b is not None and not bv:count['invalid_retry']+=1
                # A repaired union remains a late diagnostic; never feed it to a strategy.
                usable=not (count['revised_valid'] or count['lost_valid'] or count['invalid_retry'])
                count['consistent_late_recovery']=count['valid_retry_for_gap'] if usable else 0
                if s in P:
                    endpoints={cutoff-i*M for i in (range(16) if s=='SPY' else (0,15))}
                    absent={t for t in endpoints if t not in original or not x.valid(original[t])}
                    count['required_endpoint_gaps']=len(absent)
                    count['consistent_endpoint_recovery']=sum(t in rows and x.valid(rows[t]) for t in absent) if usable else 0
                    benchmarks[s]=dict(status='ok',expected=len(expected),original_valid=len(expected)-before,
                                       **dict(count))
                counters.update(count);statuses['ok']+=1
            except Exception as exc:
                statuses['request_unavailable']+=1
                if s in P:benchmarks[s]=dict(status='unavailable',reason=type(exc).__name__,
                                            expected=len(expected),original_valid=len(expected)-before)
        results[label]=dict(selected=len(symbols),statuses=dict(statuses),counts=dict(counters))
    for s in P:
        if s not in benchmarks:
            benchmarks[s]=dict(status='not_needed' if not gaps(s) else 'budget_skipped',
                               expected=len(expected),original_valid=len(expected)-gaps(s))
    return dict(feed=feed,through=cutoff.isoformat(),request_cap=MAX_REQUESTS,requests=requests,
                wall_start_budget_seconds=WALL_BUDGET_SECONDS,groups=results,benchmarks=benchmarks,
                interpretation='Late same-feed diagnostic only; no price imputation, execution-time receipt or strategy changes.' )
