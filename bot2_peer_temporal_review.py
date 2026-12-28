"""Offline period-by-period analysis of an authenticated temporal receipt.

Use prior observed decision cutoffs (not fit-to-performance segments).
Counts describe the raw-in-memory census at the receipt's capture time.
Optimistic cause-specific deficit headroom is not a recovery result.
No market requests, strategy, execution, price reconstruction or orders.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from bot2_data_confidence import timestamp
from bot2_peer_market_review import review, RANGE, K

UNRESOLVED=('range_overlap','native_unavailable','native_conflict','invalid_minute')


def period_review(report,frozen,published,cutoffs=()):
    """Cutoffs are inclusive exact completed entry boundaries in this receipt."""
    validated=review(report,frozen,published)
    details=validated.get('temporal_detail')
    if details is None:
        return dict(status='unavailable',reason='Validated per-boundary temporal reasons required')
    a=report['peer_range_recovery']['data'];need=a['required_distinct_for_all_targets']
    rows=details['universe'];times=[timestamp(r['time']) for r in rows]
    cuts=[timestamp(t) for t in cutoffs]
    if cuts!=sorted(set(cuts)) or not set(cuts)<=set(times):
        raise ValueError('Cutoffs must be unique increasing observed entry times')
    out=[];start=0
    bounds=[times.index(t)+1 for t in cuts]+[len(times)]
    for stop in bounds:
        subset=rows[start:stop];period=dict(boundaries=len(subset),first=subset[0]['time'] if subset else None,last=subset[-1]['time'] if subset else None,groups={})
        for g in ('universe','quality_cohort'):
            alts=a['groups'][g]['alternatives'];size=a['groups'][g]['symbols']
            group=details[g][start:stop];why=Counter();anchors=Counter();ref=Counter()
            for row in group:
                why.update(row['range_reasons']);anchors.update(row['anchor_pairs']);ref.update(row['hybrid_reference'])
            coverage={};risk={}
            for label in RANGE:
                r=alts[label]['boundary_rows'][start:stop] if group else []
                coverage[label]=dict(observed=sum(x['distinct_observed'] for x in r),
                    full_target_pass_boundaries=sum(x['target_gate_pass']==size for x in r),
                    target_gate_pass_slots=sum(x['target_gate_pass'] for x in r))
                risk[label]={k:{key:sum(x[key][k] for x in r) for key in ('breadth_pass','false_pass','unresolved_pass')} for k in K}
            if sum(why.values())!=size*len(group):raise ValueError('Invalid period size')
            period['groups'][g]=dict(symbols=size,slots=size*len(group),coverage=coverage,
                anchors=dict(anchors),reasons=dict(why),reference=dict(ref),
                native_known_hybrid_unknown=sum(r['native_close_observed_hybrid_unresolved'] for r in group),
                sip_direction_observed=sum(r['sip_minute_observed'] for r in group),breadth_risk=risk)
        why_universe=period['groups']['universe']['reasons']
        hybrid=a['groups']['universe']['alternatives']['hybrid_range']['boundary_rows'][start:stop] if subset else []
        gaps=[max(0,need-x['full_market_observed']) for x in hybrid]
        period['failed_boundaries']=sum(x>0 for x in gaps);period['full_market_deficit']=sum(gaps)
        # Pure upper bound: even perfect resolution of a cause cannot add more
        # than its actual membership, and cannot cover more than each deficit.
        period['optimistic_cause_headroom']={
            cause:dict(unresolved_slots=why_universe.get(cause,0),
                       at_most_deficit_closed=sum(min(gap,r['range_reasons'].get(cause,0)) for gap,r in zip(gaps,subset)),
                       at_most_failed_boundaries_closed=sum(0<gap<=r['range_reasons'].get(cause,0) for gap,r in zip(gaps,subset)))
            for cause in UNRESOLVED}
        # Report only actually sampled quote times in this period. No
        # assumption of coverage at unsampled points; never pool stale slots.
        time_set={x['time'] for x in subset}
        q=validated.get('temporal_quote_detail')
        period['quote_samples']=None if q is None else {g:[r for r in q[g] if r['time'] in time_set] for g in q}
        out.append(period);start=stop
    return dict(status='measured',session=report['session'],through=report['through'],capture_status=validated.get('capture_status'),
                periods=out,required_distinct=need,
                caveat='Observed cause counts within one receipt, not independent days. Best-case headroom is not a usable direction, qualifying trade, or expected recovery. Reference SIP is delayed; no live substitution.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    p.add_argument('--cutoff',action='append',default=[])
    a=p.parse_args();print(json.dumps(period_review(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published,a.cutoff),indent=2,allow_nan=False))
