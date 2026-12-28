"""Offline feasibility of the endpoint-complement challenger and fixed samples.

Authenticated existing aggregate margins cannot identify price-envelope
separation or symbol membership across feed/availability categories. Bound
the maximum possible additions (zero lower bound). Fixed regular-session
sampling is a pre-registered diagnostic proposal, not current collector code.
"""
import argparse
import json
from pathlib import Path
from bot2_peer_market_review import review
from bot2_data_confidence import timestamp
from bot2_gap_retry import decision_times,peer_quote_plan,M

FIXED_OFFSETS={'morning':(25,40,55),'midday':(25,130,235),'closed':(130,235,340)}


def fixed_plan(frozen,cutoff,slot):
    """Fixed offsets from regular open, no outcomes, substitution or extra GET.

    Retain only already completed decisions. The missing offsets stay explicit;
    do not fill them with alternative times to make the samples comparable.
    Shortened sessions are excluded from this regular-day proposal.
    """
    if slot not in FIXED_OFFSETS:raise ValueError('Unknown slot')
    window=frozen['window'];start=timestamp(window['open']);close=timestamp(window['close'])
    if close-start!=390*M:return dict(status='excluded_nonregular_session',slot=slot)
    cutoff=timestamp(cutoff)
    n,_,_,batches=peer_quote_plan(frozen,cutoff)
    eligible=set(decision_times(frozen,cutoff));wanted=[start+k*M for k in FIXED_OFFSETS[slot]]
    selected=[t for t in wanted if t in eligible];stamps=sorted({t for d in selected for t in (d-15*M,d)})
    planned=len(stamps)*len(batches)
    if len(selected)>3 or planned>36:raise ValueError('Unexpected fixed plan budget')
    return dict(status='research_plan_only',slot=slot,eligible_boundaries=n,
                selected=[t.isoformat() for t in selected],missing=[t.isoformat() for t in wanted if t not in eligible],
                requested_endpoints=len(stamps),planned_batches=planned,
                caveat='Fixed regular-session diagnostic proposal; same request cap. Prior-only frozen population; no live strategy changes.')


def opportunity(report,frozen,published):
    """Count exact per-sample cause margins and optimistic incremental bounds.

    Any strict complement needs an unresolved baseline, a native-unavailable
    pair, and at least one accepted fresh quote at an original-missing
    endpoint. The joint identities/price intervals are not published.
    """
    validated=review(report,frozen,published)
    detail=validated.get('temporal_detail');q=validated.get('temporal_quote_detail')
    if detail is None or q is None:return dict(status='unavailable',reason='Missing validated temporal and sampled quote margins')
    base=report['peer_quote_recovery']['data']['evaluation'];need=base['required_distinct_for_all_targets'];out={}
    for g,rows in q.items():
        why={r['time']:r for r in detail[g]};b=base['groups'][g]['alternatives']['range_or_quote_band']['boundary_rows'] if rows else []
        results=[]
        for row,r in zip(rows,b):
            if row['time']!=r['time']:raise ValueError('Sample boundary mismatch')
            missing=row['original_missing'];first=missing['first'].get('fresh',0);last=missing['last'].get('fresh',0)
            native=why[row['time']]['range_reasons'].get('native_unavailable',0)
            unresolved=row['symbols']-r['distinct_observed'];upper=min(native,unresolved,first+last)
            deficit=max(0,need-r['full_market_observed'])
            results.append(dict(time=row['time'],symbols=row['symbols'],baseline_observed=r['distinct_observed'],
                native_unavailable=native,unresolved_baseline=unresolved,missing_fresh_endpoints=first+last,
                strict_complement_additions_bound=[0,upper],
                full_market_deficit=deficit,
                maximum_count_deficit_closed=min(deficit,upper) if g=='universe' else None))
        out[g]=results
    return dict(status='bounded',session=report['session'],groups=out,
                caveat='Optimistic marginal-only capacity bound; no actual new direction, coverage repair, reference agreement or trading inference.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args();print(json.dumps(opportunity(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),indent=2,allow_nan=False))
