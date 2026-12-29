"""Pre-registered, offline venue-local displayed-book pressure challenger.

Cont/Kukanov/Stoikov OFI is defined on order book events. Moomoo pushes
snapshots without an independently verified event sequence; this is a proxy,
not actual order flow, signed trades, executable NBBO or a prediction model.
A candidate may defer once by five seconds; full original entry/risk checks
and independent executable replay would still be required. No orders.
"""
from bisect import bisect_left
from collections import Counter, defaultdict
from datetime import timedelta
from math import fsum, isfinite
from bot2_crossfeed_asof import _dt, _window, _names
from bot2_moomoo_readonly import BENCHMARKS, code, _ms
from bot2_moomoo_stream_review import VENUES, MAX_FRAMES, _book

VERSION='venue_pressure_defer_v1'
STEP=timedelta(seconds=5)
N_WINDOWS=3
MAX_AGE=STEP
SOURCE='https://arxiv.org/abs/1011.6402'
QUEUE_SOURCE='https://arxiv.org/abs/1512.03492'
PUSH_DOC='https://open.moomoo.com/api/quote/push/data-format'


def _positive(x):
    return type(x) in (int,float) and isfinite(x) and 0<x<=10**16


def _valid_top(x):
    return (isinstance(x,(tuple,list)) and len(x)==4
            and all(_positive(v) for v in x) and x[0]<x[1])


def _top(data):
    """Reject missing, ambiguous repeated price levels or unsorted lists.

    Top-level contents only, no cross-venue aggregation or MPID inference.
    Even strict sorted levels do not attest a true consolidated venue book.
    """
    venue,item=_book(data)
    if venue is None:return None,None
    if not isinstance(item,tuple) or not _valid_top(item[1]):return venue,None
    for k in ('bid_list','ask_list'):
        rows=data[k]
        if not 1<=len(rows)<=60 or any(not isinstance(r,dict) or not _positive(r.get('price'))
                                         or not _positive(r.get('volume')) for r in rows):
            return venue,None
        p=[r['price'] for r in rows]
        if not all((a>b if k=='bid_list' else a<b) for a,b in zip(p,p[1:])):
            return venue,None
    return venue,item


def ofi_increment(previous,current):
    """Displayed best-level OFI proxy using the published event formula.

    Denominator is average displayed queue size across prior/current sides
    for scale normalization; never sums volumes across different venues.
    """
    if not _valid_top(previous) or not _valid_top(current):
        raise ValueError('invalid top of displayed book')
    b0,a0,qb0,qa0=previous;b,a,qb,qa=current
    e=(qb if b>=b0 else 0)-(qb0 if b<=b0 else 0)-(qa if a<=a0 else 0)+(qa0 if a>=a0 else 0)
    depth=(qb0+qa0+qb+qa)/4
    return e,depth


def _queue(top):
    return (top[2]-top[3])/(top[2]+top[3])


def _spans(intervals,o,c,a):
    if not isinstance(intervals,(tuple,list)) or len(intervals)>20:
        raise ValueError('unbounded transport intervals')
    result=[]
    for raw in intervals:
        if not isinstance(raw,(tuple,list)) or len(raw)!=2:raise ValueError('invalid transport interval')
        s,e=map(_dt,raw)
        if not o<=s<e<=min(c,a) or (result and s<result[-1][1]):
            raise ValueError('ambiguous or out-of-session transport')
        result.append((s,e))
    return result


def _index(frames,requested,spans,o,c,a):
    """Preserve causal updates; stale/reordered/conflicting data veto future windows.

    Duplicate identical same-event snapshots are not independent flow events.
    A bad message never silently selects an older valid book. State resumes
    only when strictly newer valid same-venue data actually arrives.
    """
    if not isinstance(frames,(list,tuple)) or len(frames)>MAX_FRAMES:raise ValueError('unbounded frames')
    series=defaultdict(list);state={};counts=Counter();prev=o
    for r in frames:
        if not isinstance(r,dict):raise ValueError('invalid frame record')
        receive=_dt(r['received_at'])
        if not prev<=receive<=c:raise ValueError('nonmonotonic or out-of-session receive time')
        prev=receive
        if receive>=a:counts['not_known_at_audit_cutoff']+=1;continue
        f=r.get('frame')
        if not isinstance(f,dict):raise ValueError('malformed frame')
        if f.get('type')!='ORDER_BOOK':counts['non_book_frame']+=1;continue
        if f.get('symbol') not in requested or not isinstance(f.get('data'),dict):
            raise ValueError('unexpected order book scope')
        seg=next((j for j,(s,e) in enumerate(spans) if s<=receive<e),None)
        if seg is None:counts['outside_attested_transport']+=1;continue
        sent=_ms(f.get('timestamp'))
        if sent is None or not o<=sent<=receive:raise ValueError('invalid server-send time')
        venue,item=_top(f['data'])
        if venue is None:counts['unknown_venue']+=1;continue
        key=seg,requested[f['symbol']],venue
        old=state.get(key)
        event=item[0] if item is not None else None
        values=item[1] if item is not None else None
        # Track sequence maxima even after bad events. Explicit time equality
        # with distinct values is ambiguous; do not use packet order as tie break.
        valid=(item is not None and spans[seg][0]<=event<=sent<=receive
               and receive-event<=MAX_AGE)
        if old is not None:
            os,ot,ov,ok=old
            if sent<os or (event is not None and ot is not None and event<ot):valid=False
            if valid and event==ot and values==ov and ok and sent>=os:
                state[key]=(sent,ot,ov,True);counts['identical_event_repeat']+=1;continue
            if sent==os or (event is not None and event==ot):valid=False
        if not valid:
            counts['invalid_stale_or_reordered_book']+=1
            series[key].append((receive,None,None))
            max_send=max(sent,old[0]) if old else sent
            max_event=max((v for v in (event,old[1] if old else None) if v is not None),default=None)
            state[key]=(max_send,max_event,None,False)
            continue
        state[key]=(sent,event,values,True)
        series[key].append((receive,event,values));counts['valid_distinct_book_updates']+=1
    # Build parallel sorted receipt keys for bounded bisect windows.
    return {k:(tuple(x[0] for x in v),v) for k,v in series.items()},dict(counts)


def _window_pressure(series,start,end):
    """OFI proxy over actual receipt-time window [start,end), with fresh baseline."""
    if not series:return dict(status='missing_explicit_venue')
    times,rows=series
    lo=bisect_left(times,start);hi=bisect_left(times,end)
    if not lo:return dict(status='missing_pre_window_book')
    previous=rows[lo-1]
    if previous[1] is None or start-previous[1]>MAX_AGE:
        return dict(status='invalid_or_stale_pre_window_book')
    if lo==hi:return dict(status='no_distinct_update')
    increments=[];depths=[]
    for curr in rows[lo:hi]:
        if curr[1] is None or curr[0]-previous[1]>MAX_AGE:
            return dict(status='invalid_or_discontinuous_window')
        inc,depth=ofi_increment(previous[2],curr[2])
        increments.append(inc);depths.append(depth);previous=curr
    if end-previous[1]>MAX_AGE:return dict(status='stale_at_window_end')
    flow=fsum(increments)/fsum(depths);queue=_queue(previous[2])
    pressure=('buy' if flow>0 and queue>0 else 'sell' if flow<0 and queue<0 else 'neutral_or_mixed')
    return dict(status='measured_proxy',distinct_updates=len(increments),ofi_over_mean_depth=flow,
                terminal_queue_imbalance=queue,pressure=pressure)


def _features(idx,spans,units,sym,start,end):
    seg=next((j for j,(s,e) in enumerate(spans) if s<=start<end<=e),None)
    result={}
    for venue in VENUES:
        if seg is None:result[venue]=dict(status='transport_not_attested')
        elif (sym,venue) not in units:result[venue]=dict(status='size_unit_continuity_unverified')
        else:result[venue]=_window_pressure(idx.get((seg,sym,venue)),start,end)
    return result


def _sustained(windows,pressure):
    return all(v.get('status')=='measured_proxy' and v['pressure']==pressure
               for w in windows for v in w.values())


def _valid_windows(windows):
    return all(v.get('status')=='measured_proxy' for w in windows for v in w.values())


def classify(windows,confirmation=None):
    """One locked policy, no parameter search or trading inference."""
    if len(windows)!=N_WINDOWS or any(set(w)!=set(VENUES) for w in windows):
        raise ValueError('require exact 3-window two-venue design')
    if not _valid_windows(windows):return 'unknown_origin_flow'
    if not _sustained(windows,'sell'):return 'original_timing_requires_original_guards'
    if confirmation is None:return 'deferred_observation_unavailable'
    if set(confirmation)!=set(VENUES):raise ValueError('wrong confirmation venues')
    if not _valid_windows([confirmation]):return 'deferred_observation_unavailable'
    if _sustained([confirmation],'buy'):return 'deferred_confirmation_requires_all_guards'
    return 'deferred_no_confirmation'


def review(frames,intervals,roster,opening,closing,audit_at,decisions,unit_attestations=()):
    """Fixed 26-stock cohort + four benchmarks, original 5-minute decision boundaries.

    unit_attestations are independently verified same-symbol/venue consistent
    queue-size scales, not guessed from raw snapshot fields. No default
    assumptions. This function returns transient feature-only research rows;
    future authorized runner should persist only aggregate summaries.
    """
    names=_names(roster)
    if len(names)!=30 or not set(BENCHMARKS)<=set(names):raise ValueError('exact 26+4 frozen book roster required')
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(d<o+timedelta(minutes=25) for d in ds):raise ValueError('original decision history required')
    spans=_spans(intervals,o,c,a)
    if not isinstance(unit_attestations,(list,tuple)) or len(unit_attestations)>60:
        raise ValueError('unbounded or invalid unit attestations')
    units=set()
    for pair in unit_attestations:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or pair[0] not in names or pair[1] not in VENUES or tuple(pair) in units:
            raise ValueError('invalid unit attestation')
        units.add(tuple(pair))
    idx,counts=_index(frames,{code(s):s for s in names},spans,o,c,a)
    entries=[];summary=Counter()
    for d in ds:
        for sym in names:
            windows=[_features(idx,spans,units,sym,d-(N_WINDOWS-i)*STEP,d-(N_WINDOWS-i-1)*STEP)
                     for i in range(N_WINDOWS)]
            confirm=None
            # Only one fixed later cutoff, not a hunt for a favorable price.
            if _sustained(windows,'sell') and d+STEP<=min(a,c):
                confirm=_features(idx,spans,units,sym,d,d+STEP)
            status=classify(windows,confirm)
            entry=dict(symbol=sym,decision=d.isoformat(),status=status,
                       original_pressure_windows=windows,confirmation_window=confirm,
                       deferred_cutoff=(d+STEP).isoformat() if _sustained(windows,'sell') else None,
                       cohort_member=sym not in BENCHMARKS)
            entries.append(entry)
            if sym not in BENCHMARKS:summary[status]+=1
    return dict(schema=VERSION,controls=dict(window_seconds=5,windows=3,maximum_age_seconds=5,
                confirmation_delay_seconds=5,explicit_venues=list(VENUES),parameter_variants=1),
                counts=counts,unit_attested_symbol_venues=len(units),entries=entries,
                cohort_status=dict(summary),expected_cohort_decisions=len(ds)*26,
                event_sequence_verified=False,consolidated_bbo_verified=False,
                simulation_admitted=False,execution_admitted=False,orders_submitted=0)
