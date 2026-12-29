"""Offline IEX-only prior/next quote evidence for a fixed +5s shadow deferral.

This does not simulate execution or infer fills from quotes. A five-second
deferred entry cannot use the complete first minute's open/low/high as a
post-fill path. Requires actual arrival clocks and attested stream scope.
Neither Moomoo depth nor delayed SIP is a replacement execution quote.
"""
from bisect import bisect_left,bisect_right
from collections import Counter,defaultdict
from datetime import timedelta
from math import isfinite
from bot2_crossfeed_asof import _dt,_window,_names,M
from bot2_data_confidence import prior_quote,valid
from bot2_expansion import execution_ok
from bot2_moomoo_readonly import BENCHMARKS

STEP=timedelta(seconds=5)
POST=timedelta(seconds=2) # unchanged historical quote-pair sensitivity horizon
MAX_QUOTES=200000


def _positive(x):
    return type(x) in (int,float) and isfinite(x) and x>0


def _spans(intervals,o,c,a):
    if not isinstance(intervals,(tuple,list)) or len(intervals)>20:raise ValueError('bounded attested transport')
    spans=[]
    for raw in intervals:
        if not isinstance(raw,(list,tuple)) or len(raw)!=2:raise ValueError('malformed interval')
        s,e=map(_dt,raw)
        if not o<=s<e<=min(a,c) or (spans and s<spans[-1][1]):raise ValueError('ambiguous transport')
        spans.append((s,e))
    return spans


def _index(records,roster,spans,o,c,a):
    if not isinstance(records,(tuple,list)) or len(records)>MAX_QUOTES:raise ValueError('unbounded quote records')
    idx=defaultdict(list); latest={};counts=Counter();prev=o
    for r in records:
        if not isinstance(r,dict) or r.get('feed')!='iex' or r.get('symbol') not in roster:
            raise ValueError('only exact scoped live IEX receipts')
        q=r.get('quote')
        if not isinstance(q,dict):raise ValueError('malformed quote')
        t,rec=map(_dt,(q['t'],r['received_at']))
        if not prev<=rec<=c or not o<=t<=rec:
            raise ValueError('future event or nonmonotonic arrival timestamp')
        prev=rec
        if rec>=a:counts['not_known_at_audit_cutoff']+=1;continue
        seg=next((j for j,(s,e) in enumerate(spans) if s<=rec<e),None)
        if seg is None or t<spans[seg][0]:
            counts['outside_attested_transport']+=1;continue
        key=(seg,r['symbol'])
        values=tuple(q.get(k) for k in ('bp','ap','bs','as'))
        good=all(_positive(x) for x in values) and values[0]<values[1]
        old=latest.get(key)
        if old and t==old[0] and good and values==old[1] and old[2]:
            counts['identical_repeat']+=1;continue
        if old and t<=old[0]:good=False
        if not good:
            counts['invalid_or_conflicting_update']+=1
            idx[key].append((rec,t,None))
            latest[key]=(max(t,old[0]) if old else t,None,False)
            continue
        clean=dict(t=t,**dict(zip(('bp','ap','bs','as'),values)))
        latest[key]=(t,values,True);idx[key].append((rec,t,clean))
        counts['valid_distinct_updates']+=1
    return {k:(tuple(v[0] for v in vals),vals) for k,vals in idx.items()},dict(counts)


def _pair(series,cutoff,span,plan,a):
    out=dict(prior_status='unavailable',post_status='unavailable',tight_execution_guard=None,
             displayed_post_price_support=None,post_quote_actual_receipt=False)
    if span is None:
        out['prior_status']='transport_not_attested';out['post_status']='transport_not_attested';return out
    if not series:
        out['prior_status']='no_prior_quote';out['post_status']='no_post_update';return out
    times,values=series
    i=bisect_left(times,cutoff)
    prior=values[i-1] if i else None
    if prior is None:out['prior_status']='no_prior_quote'
    elif prior[2] is None:out['prior_status']='invalid_latest_quote'
    else:
        q=prior[2];out['prior_status']=prior_quote(q,cutoff)
        if out['prior_status']=='fresh':
            cost=max(.02,round(q['ap']-q['bp']+.01,6))
            out['tight_execution_guard']=execution_ok(q['bp'],q['ap'],plan['limit'],plan['stop'],cost)
            out['prior_ask_within_bracket']=plan['stop']<q['ap']<=plan['limit']
    # For a true two-second future evidence window require complete attested
    # coverage through the horizon, not merely receipt of whichever quote suits.
    end=cutoff+POST
    if end>min(span[1],a):
        out['post_status']='post_window_unobserved';return out
    j=bisect_right(times,cutoff);k=bisect_left(times,end)
    # Events stamped at or before cutoff but received after are not pre or post.
    candidates=[v for v in values[j:k] if v[1]>cutoff]
    if not candidates:
        out['post_status']='no_post_update';return out
    first=candidates[0]
    if first[2] is None:
        out['post_status']='invalid_first_post_update';return out
    if any(v[1]==first[1] and v[2] is None for v in candidates[1:]):
        out['post_status']='ambiguous_first_post_update';return out
    out['post_status']='first_post_update_observed';out['post_quote_actual_receipt']=True
    out['displayed_post_price_support']=plan['stop']<first[2]['ap']<=plan['limit']
    # Quote prices/sizes are indicative and queue/venue routing unknown.
    return out


def review(records,intervals,roster,plans,opening,closing,audit_at,decisions):
    """Fixed possible original candidates, same planned bracket at original/+5s.

    Returns evidence statuses only, never a combined BBO or fill/exit. No
    future use to revise origin signal; after-update is separate sensitivity.
    Plans already qualified by the original controls have to be validated
    independently by the caller. This code does not authorize collection.
    """
    names=_names(roster)
    if len(names)!=26 or set(names)&set(BENCHMARKS):raise ValueError('exact frozen candidate cohort')
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(not o+25*M<=d<o+345*M for d in ds):raise ValueError('original entry window required')
    if not isinstance(plans,(tuple,list)) or len(plans)>26*len(ds):raise ValueError('candidate plan bound')
    spans=_spans(intervals,o,c,a);idx,counts=_index(records,set(names),spans,o,c,a)
    results=[];seen=set();status=Counter()
    for p in plans:
        if not isinstance(p,dict) or p.get('symbol') not in names:
            raise ValueError('foreign candidate')
        s=p['symbol'];d=_dt(p['decision'])
        if (d not in ds or (s,d) in seen or not all(_positive(p.get(x)) for x in ('limit','stop','target'))
                or not p['stop']<p['limit']<p['target'] or type(p.get('qty')) is not int or p['qty']<=0
                or p.get('original_candidate_qualified') is not True):
            raise ValueError('invalid original qualified candidate plan')
        seen.add((s,d));row={'symbol':s,'origin':d.isoformat(),'cutoffs':{}}
        for lag in (0,5):
            cut=d+timedelta(seconds=lag)
            seg=next((i for i,(x,y) in enumerate(spans) if x<cut<=y and cut<=a),None)
            span=spans[seg] if seg is not None else None
            val=_pair(idx.get((seg,s)),cut,span,p,a)
            row['cutoffs'][str(lag)]=dict(cutoff=cut.isoformat(),**val)
            status[str(lag)+'/'+val['prior_status']+'/'+val['post_status']]+=1
        results.append(row)
    return dict(schema='bot2_deferred_quote_evidence_v1',counts=counts,expected_candidate_plans=len(plans),
                status_counts=dict(status),entries=results,quote_feed='iex',moomoo_book_substitution=False,
                delayed_sip_substitution=False,fill_verified=False,executable_nbbo_verified=False,
                original_strategy_guard_changed=False,execution_admitted=False,orders_submitted=0)


def first_minute_path_constraint(bar,fill_at,stop,target):
    """Classify ambiguity of full minute OHLC when a candidate fills mid-minute.

    Only independently valid same-feed, correctly aligned complete minute bars
    may be passed in. Even 'no_cross' is a price-range diagnostic, not an
    executable stop/target fill or guarantee against incomplete venue data.
    """
    fill=_dt(fill_at)
    if not _positive(stop) or not _positive(target) or not stop<target:
        raise ValueError('invalid bracket')
    if not isinstance(bar,dict) or not valid(bar):return 'missing_or_invalid_minute'
    start=fill.replace(second=0,microsecond=0)
    if _dt(bar['t'])!=start:raise ValueError('wrong full-minute alignment')
    stop_touch=bar['l']<=stop;target_touch=bar['h']>=target
    if not stop_touch and not target_touch:return 'full_range_no_cross_diagnostic'
    if fill>start:return 'ambiguous_pre_or_post_fill_cross'
    return 'full_minute_cross_sequence_and_fill_unverified'
