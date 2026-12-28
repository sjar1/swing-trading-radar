"""Offline matched-cutoff IEX / delayed-SIP coverage bounds, never live repair.

Published aggregate counts do not identify the same symbol/minute across
feeds. Compute sharp marginal-only presence bounds, sharpen across the
disjoint prior-only cohort/remainder and individually identified benchmarks.
No raw data, credentials, network, trading signals or feed substitution.
"""
import argparse
from datetime import timedelta
import json
from pathlib import Path
from bot2_data_cohort import rank
from bot2_data_confidence import timestamp,snapshot_id

M=timedelta(minutes=1)
BENCHMARKS=('SPY','QQQ','DIA','IWM')
BLOCK_KEYS={'agreement','conflict','native_only','missing_native_complete_minute','missing_both'}
CELLS=('both_present','sip_only','iex_only','both_unusable')


def _count(v,n):
    if type(v) is not int or not 0<=v<=n:raise ValueError('Invalid coverage count')
    return v


def bounds(n,iex,sip):
    """Sharp feasible cell ranges, conditional solely on the two margins."""
    if type(n) is not int or n<0:raise ValueError('Invalid population')
    _count(iex,n);_count(sip,n)
    lo=max(0,iex+sip-n);hi=min(iex,sip)
    return dict(expected=n,iex=iex,sip=sip,cells={
        'both_present':[lo,hi],
        'sip_only':[sip-hi,sip-lo],
        'iex_only':[iex-hi,iex-lo],
        'both_unusable':[n-iex-sip+lo,n-iex-sip+hi]})


def combine(parts):
    """Sum disjoint population bounds, not intersecting/repeated samples."""
    if not parts:raise ValueError('Need disjoint populations')
    return dict(expected=sum(p['expected'] for p in parts),iex=sum(p['iex'] for p in parts),
                sip=sum(p['sip'] for p in parts),cells={
                    k:[sum(p['cells'][k][i] for p in parts) for i in (0,1)] for k in CELLS})


def _margins(q,minutes,n):
    if q['expected_minutes']!=minutes*n or q['expected_five_minute_blocks']!=minutes//5*n:
        raise ValueError('Frozen population denominator mismatch')
    v=_count(q['valid_minutes'],minutes*n)
    bins=minutes//5*n;blocks=q['blocks']
    if set(blocks)-BLOCK_KEYS or sum(_count(x,bins) for x in blocks.values())!=bins:
        raise ValueError('Invalid five-minute block partition')
    native=sum(blocks.get(k,0) for k in ('agreement','conflict','native_only'))
    complete=sum(blocks.get(k,0) for k in ('agreement','conflict','missing_native_complete_minute'))
    if not 5*complete<=v<=5*complete+4*(bins-complete):
        raise ValueError('Minute total contradicts complete five-minute blocks')
    return {'minute':(minutes*n,v),'native_five_minute':(bins,native),
            'complete_minute_five':(bins,complete)}


def audit(report,frozen,publication):
    """Validate frozen identity and matched cutoff, bound unknown intersections.

    Publication must be the actual artifact timestamp. Upstream authenticity,
    hashes and artifact ownership are verified by the caller, not inferred.
    """
    w=frozen['window'];start=timestamp(w['open']);close=timestamp(w['close'])
    cap=timestamp(report['captured_at']);pub=timestamp(publication)
    cohort=rank(frozen);n=len(frozen['volumes']);c=len(cohort)
    if (report['mode']!='PAPER_DRY_RUN' or type(report['orders_submitted']) is not int
            or report['orders_submitted']!=0 or report['raw_retention']!='temporary_runner_only'
            or report['session']!=w['date'] or report['snapshot_id']!=snapshot_id(frozen)
            or report['quality_cohort']['symbols']!=cohort or not 0<c<=n or cap>pub):
        raise ValueError('Invalid frozen zero-order receipt')
    out=dict(session=w['date'],status=report['status'],through=report['through'],
             captured_at=cap.isoformat(),artifact_published=pub.isoformat(),snapshot_id=report['snapshot_id'])
    available=min(cap-20*M,close)
    expected_blocks=(available-start)//(5*M)
    if report['status']=='waiting_for_matched_feed':
        if report['through'] is not None or report['feeds'] or expected_blocks>=5:raise ValueError('Invalid waiting receipt')
        return dict(out,comparison_status='unavailable',reason='No matched cutoff')
    if report['status'] not in ('partial','closed'):
        raise ValueError('Unknown matched report status')
    cutoff=timestamp(report['through'])
    minutes=(cutoff+M-start)//M
    if (cutoff+M!=start+minutes*M or not 0<minutes or minutes%5 or minutes>(close-start)//M
            or minutes//5!=expected_blocks or (report['status']=='closed')!=(cutoff==close-M)):
        raise ValueError('Invalid matched chronology or cutoff')
    if any(report.get('feeds',{}).get(f,{}).get('status')!='ok' for f in ('iex','sip')):
        return dict(out,comparison_status='unavailable',reason='Both feed aggregates required')
    values={};bench={}
    for f in ('iex','sip'):
        q=report['feeds'][f]['quality'];sub=q['quality_cohort']
        u=_margins(q,minutes,n);co=_margins(sub,minutes,c)
        rest={}
        for metric in u:
            expected=u[metric][0]-co[metric][0];present=u[metric][1]-co[metric][1]
            _count(present,expected)
            rest[metric]=(expected,present)
        # Validate the unselected remainder's minute/block feasibility too.
        vr=rest['minute'][1];bc=rest['complete_minute_five'][1];nb=rest['complete_minute_five'][0]
        if not 5*bc<=vr<=5*bc+4*(nb-bc):raise ValueError('Remainder minute totals inconsistent')
        if q['proxy_minutes']!=sub['proxy_minutes'] or set(q['proxy_minutes'])!=set(BENCHMARKS):
            raise ValueError('Benchmark aggregate identity mismatch')
        bench[f]={s:_count(q['proxy_minutes'][s],minutes) for s in BENCHMARKS}
        values[f]={'universe':u,'cohort':co,'remainder':rest}
    metrics={}
    for metric in values['iex']['universe']:
        groups={}
        for g in ('universe','cohort','remainder'):
            expected,a=values['iex'][g][metric];_,b=values['sip'][g][metric]
            groups[g]=bounds(expected,a,b)
        refined=combine([groups['cohort'],groups['remainder']])
        groups['universe_stratified']=refined
        metrics[metric]=groups
    individual={s:bounds(minutes,bench['iex'][s],bench['sip'][s]) for s in BENCHMARKS}
    return dict(out,comparison_status='bounded',minutes=minutes,metrics=metrics,
                benchmarks=dict(individual=individual,stratified=combine(list(individual.values()))),
                caveat='Mathematical presence bounds for matched-cutoff aggregates only. Delayed SIP is not live IEX and cannot repair absent IEX observations; equal absence is not coverage. No exact cross-feed match, quote, trade, profitability or execution inference.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('report',type=Path);p.add_argument('frozen',type=Path);p.add_argument('--published',required=True)
    a=p.parse_args()
    print(json.dumps(audit(json.loads(a.report.read_text()),json.loads(a.frozen.read_text()),a.published),allow_nan=False,indent=2))
