"""Offline IEX native range-dominance breadth hypothesis, research only.

A completed five-minute bar is a set of observed eligible trade prices, not
an observed close for each missing minute. As a distinct conservative context
measurement, compare disjoint high/low envelopes of the aligned blocks, using
an exact minute anchor only where it exists. Unknown/overlap abstains. Never
write a synthetic minute, claim an unobserved price, relax the original gate,
or label the result as live execution. Requires temporary raw inputs; the
public aggregate archives cannot reconstruct these comparisons.
"""
from collections import Counter
from math import ceil
import bot2_peer_breadth as p
import bot2_data_confidence as c
import bot2_data_cohort as cohort


def separated(first,last):
    """Strict ternary separation; boundary equality of nonpoints is unknown."""
    if first is None or last is None:return None
    lo,hi=first;lower,upper=last
    if lower>hi:return 1
    if upper<lo:return -1
    if lo==hi==lower==upper:return 0
    return None


def interval(exact,native):
    if exact is not None:
        if not c.valid(exact):return None,'invalid_minute'
        v=exact['c']
        if c.valid(native) and not native['l']<=v<=native['h']:return None,'native_conflict'
        return (v,v),'exact'
    if not c.valid(native):return None,'native_unavailable'
    return (native['l'],native['h']),'native_envelope'


def direction(first,last,native_first,native_last):
    """Return exact original direction, pure range and a separate hybrid proxy."""
    exact=c._direction(first,last)
    pure=separated((native_first['l'],native_first['h']) if c.valid(native_first) else None,
                   (native_last['l'],native_last['h']) if c.valid(native_last) else None)
    a,sa=interval(first,native_first);b,sb=interval(last,native_last)
    if exact is not None:
        # The original exact price measurement is never overridden. A native
        # conflict disqualifies the pure-envelope observation, not the minute.
        return exact,None if 'native_conflict' in (sa,sb) else pure,exact,'original_exact_conflict' if 'native_conflict' in (sa,sb) else 'original_exact'
    if 'invalid_minute' in (sa,sb):return None,None,None,'invalid_minute'
    if 'native_conflict' in (sa,sb):return None,None,None,'native_conflict'
    if a is None or b is None:return None,pure,None,'native_unavailable'
    hybrid=separated(a,b)
    return None,pure,hybrid,('range_separated' if hybrid is not None else 'range_overlap')


def audit(snapshot,iex_minute,iex_native,sip_minute,sip_native,through):
    """Compare original, native-close, pure range and hybrid separately.

    Uses exact existing target-excluded breadth bounds and directional-risk
    cells. Reports each observation once by boundary, no raw/symbol values.
    SIP is retrospective reference, not a live feed. No strategy grid/P&L.
    """
    left=p.directions(snapshot,iex_minute,iex_native,through)
    ref=p.directions(snapshot,sip_minute,sip_native,through)
    if set(left)!=set(ref):raise ValueError('Different matched boundaries')
    names=set(snapshot['volumes']);selected=set(cohort.rank(snapshot));targets={'universe':names,'quality_cohort':selected}
    sources=('original_minute','native_close','native_envelope','hybrid_range')
    results={g:dict(support=Counter(),direction=Counter(),risk={str(t):{s:dict(cells=Counter(),boundaries=Counter()) for s in sources} for t in p.THRESHOLDS}) for g in targets}
    for stamp,observed in left.items():
        t=c.timestamp(stamp);maps={'original_minute':observed['minute'],'native_close':observed['native'],
                                    'native_envelope':{},'hybrid_range':{}};states={}
        for s in names:
            original,pure,hybrid,reason=direction(iex_minute[s].get(t-16*c.M),iex_minute[s].get(t-c.M),
                      iex_native[s].get(t-20*c.M),iex_native[s].get(t-5*c.M))
            if original!=observed['minute'][s]:raise ValueError('Original direction mismatch')
            maps['native_envelope'][s]=pure;maps['hybrid_range'][s]=hybrid;states[s]=reason
        right=ref[stamp]['minute'];rt=p.totals(names,right);tot={s:p.totals(names,v) for s,v in maps.items()}
        for g,roster in targets.items():
            rr=results[g];windows={str(k):{s:Counter() for s in sources} for k in p.THRESHOLDS}
            for s in roster:
                reason=states[s];rr['support'][reason]+=1
                original=maps['original_minute'][s];pure=maps['native_envelope'][s];hybrid=maps['hybrid_range'][s];reference=right[s]
                if original is not None and pure is not None:rr['direction']['pure_vs_original_'+('agree' if original==pure else 'disagree')]+=1
                if original is None:
                    rr['direction']['missing_original']+=1
                    if hybrid is not None:
                        rr['direction']['hybrid_on_missing']+=1
                        rr['direction']['hybrid_missing_sip_'+('unknown' if reference is None else 'agree' if reference==hybrid else 'disagree')]+=1
                n,so,sv=p.counts(names,right,s,rt);gate=max(5,ceil(.75*n))
                for label,signs in maps.items():
                    _,o,a=p.counts(names,signs,s,tot[label]);rr['support'][label+'_coverage_gate_pass']+=int(o>=gate)
                    # Same unchanged original threshold family; proxy gate is
                    # a counterfactual support measure only.
                    for k in p.THRESHOLDS:
                        ref_state=p.classify(n,so,sv,k);state=p.classify(n,o,a,k) if o>=gate else 'unknown'
                        windows[str(k)][label][p.risk_cell(ref_state,state)]+=1
            for k,rows in windows.items():
                for label,window in rows.items():p.risk_update(rr['risk'][k][label],window)
    return dict(status='research_only',session=snapshot['window']['date'],through=c.timestamp(through).isoformat(),entry_boundaries=len(left),groups={
        g:dict(symbols=len(targets[g]),support=dict(v['support']),direction=dict(v['direction']),
               directional_risk={k:{s:p.risk_report(x) for s,x in rr.items()} for k,rr in v['risk'].items()}) for g,v in results.items()},
        caveat='Range separation is a distinct observed-block direction measure, not a missing minute price. Historical inputs are not decision-time receipts; SIP is delayed; quote, strategy and order eligibility unchanged.')
