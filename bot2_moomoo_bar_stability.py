"""Offline benchmark-only push vs two later Current K-line receipt audit.

Official endpoint: https://open.moomoo.com/api/quote/realtime/cur-kline
Use 1m, unadjusted, regular only, 20 bars, exactly four benchmarks per round.
This module neither makes nor authorizes requests. The latest REST row may
still be forming, so only strictly earlier rows are candidates. Agreement
with two later reads is retrospective stability, not finality or execution.
"""
from collections import Counter
from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import _ms, code, BENCHMARKS, NY
from bot2_moomoo_stream_review import _bar
from bot2_moomoo_bounded_review import BoundedReview, M
from bot2_crossfeed_asof import PRICE_TOL

QUERY=dict(num=20,ktype=1,autype=0,extended_time=0)
MODES=('open_label','close_label')


def _round(items,r):
    if not isinstance(items,(list,tuple)) or len(items)>4:
        raise ValueError('one bounded request per benchmark')
    index={};timing={}
    for item in items:
        sym=item.get('symbol')
        if sym not in BENCHMARKS or sym in timing or item.get('query')!=QUERY:
            raise ValueError('invalid reference scope')
        s,a=map(timestamp,(item['requested_at'],item['received_at']))
        if not r.end+M<=s<=a<=r.c or s.astimezone(NY).date()!=r.s.astimezone(NY).date():
            raise ValueError('not later same-session reference')
        timing[sym]=(s,a)
        p=item.get('payload')
        if not isinstance(p,dict) or type(p.get('ret_code')) is not int or p['ret_code']!=0:
            continue
        d=p.get('data')
        rows=d.get('kline_list') if isinstance(d,dict) else None
        if not isinstance(rows,list) or len(rows)>20:continue
        parsed={}; labels=[]
        for row in rows:
            if not isinstance(row,dict) or row.get('code')!=code(sym):raise ValueError('reference wrong symbol')
            t=_ms(row.get('time_key'))
            if t is None or t.second or t.microsecond or t>a:raise ValueError('invalid reference label')
            # Latest may still be forming. Exclude prior session and all
            # extended-hours rows; exact trade-date must agree.
            if not r.o<=t<=r.c:continue
            if row.get('date')!=int(r.s.astimezone(NY).strftime('%Y%m%d')):raise ValueError('wrong trade date')
            try:v=_bar(dict(row,time_ms=row['time_key']))
            except (OverflowError,ValueError,TypeError):v=None
            # Require whole US share quantity, no inferred scaling.
            y=v[1] if v and int(v[1][-1])==v[1][-1] else None
            parsed[t]=y if t not in parsed else None
            labels.append(t)
        if labels:
            newest=max(labels)
            for t,y in parsed.items():
                if r.s<=t<=r.end and t<newest:index[sym,t]=y
    return index,timing


def _eq(a,b):
    return (a is not None and b is not None and
            all(abs(x-y)<=PRICE_TOL for x,y in zip(a[:4],b[:4])) and a[4]==b[4])


def review(reducer, first, second, *, receipts_attested=False):
    """Call only with transient actual observations; no price returned."""
    if not isinstance(reducer,BoundedReview) or reducer.finish_at is None:
        raise ValueError('require terminated bounded reducer')
    if receipts_attested is not True or not reducer.continuity:
        return dict(status='unavailable',reason='incomplete_or_unattested_stream_or_reference',
                    admitted_for_execution=False)
    a,ta=_round(first,reducer);b,tb=_round(second,reducer)
    for sym in set(ta)&set(tb):
        if tb[sym][0]<ta[sym][1]+M:raise ValueError('references not sequential independent reads')
    result={}
    for pm in MODES:
        for rm in MODES:
            groups={}
            for sym in BENCHMARKS:
                c=Counter(expected=5)
                for j in range(5):
                    end=reducer.s+(j+1)*M
                    pl=end-M if pm=='open_label' else end
                    rl=end-M if rm=='open_label' else end
                    x,y=a.get((sym,rl)),b.get((sym,rl))
                    if x is None or y is None:
                        c['reference_missing']+=1;continue
                    if not _eq(x,y):
                        c['reference_changed']+=1;continue
                    c['reference_stable']+=1
                    prev=reducer.at_close.get((pm,sym,end))
                    latest=reducer.bar_state.get((sym,pl))
                    for prefix,item in (('at_close',prev),('post_close',latest if latest and latest[0]>=end else None)):
                        v=item[1] if item else None
                        if v is None or int(v[-1])!=v[-1]:
                            c[prefix+'_missing']+=1
                        elif _eq(v,y):c[prefix+'_stable_match']+=1
                        else:c[prefix+'_disagree']+=1
                groups[sym]=dict(c)
            total=Counter()
            for c in groups.values():total.update(c)
            result[pm+'__'+rm]=dict(benchmarks=groups,total=dict(total))
    return dict(status='retrospective_diagnostic_only',pairs=result,reference_requests_observed=len(ta)+len(tb),
                final_bar_semantics_verified=False,live_coverage_restored=False,admitted_for_execution=False)
