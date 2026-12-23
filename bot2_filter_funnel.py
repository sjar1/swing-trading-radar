"""First-failure attribution for the expanded core's existing RVOL probes.

The scanner tests downstream filters even at lower RVOL; its archived level
counters are mutually exclusive terminal stages at each threshold. Native
volume recovery is a separate diagnostic, never treated as price recovery.
No raw feed requests, rules, orders, or replays; no counterfactual trade claims.
"""
import argparse
from collections import Counter
from datetime import date,datetime
import json
from pathlib import Path

from bot2_volume_reconcile import reconcile
from bot2_close_review import metrics,classify

LEVELS=(125,115,110,100,95,85,75,0)
MISSING=('missing_prior_volume','missing_current_volume')
TERMINAL={'price','coverage','missing_market','market_filter','pattern','quoted',
          'no_valid_prior','historical_quotes_denied','truncated'}
QUOTED={'quoted','no_valid_prior','historical_quotes_denied','truncated'}


def counts(row,allowed):
    if set(row)-set(allowed) or any(type(n) is not int or n<0 for n in row.values()):
        raise ValueError('Unrecognized or invalid stage count')
    return Counter(row)


def inspect(report):
    base=reconcile(report)
    if report.get('policy','original')!='original':
        raise ValueError('Original expanded scanner only')
    day=report['session'];probe=report['volume_probe']
    if set(probe['levels'])!={str(k) for k in LEVELS}:
        raise ValueError('All RVOL probes required')
    watch=report['watch']
    if len(set(watch))!=len(watch):
        raise ValueError('Duplicate watch symbol')
    totals=Counter()
    for block in probe['blocks'].values():
        row=counts(block,TERMINAL|set(MISSING)|{'valid','pass125','missing_proxy'})
        if row['valid']!=sum(row[x] for x in TERMINAL) or row['pass125']>row['valid'] or row['missing_proxy']>row['missing_market']:
            raise ValueError('Block stage reconciliation failed')
        totals.update(row)
    expected=base['expected'];valid=base['minute_valid']
    if totals['valid']!=valid:
        raise ValueError('Volume count mismatch')
    result={};previous=None
    for threshold in LEVELS:
        book=probe['levels'][str(threshold)]
        stage=counts(book['stages'],TERMINAL|set(MISSING)|{'low_volume'})
        if (sum(stage.values())!=expected or any(stage[k]!=totals[k] for k in MISSING)
            or stage['low_volume']>valid or sum(stage[k] for k in TERMINAL)!=valid-stage['low_volume']):
            raise ValueError('Level stage denominator mismatch')
        if previous is not None and (stage['low_volume']>previous['low_volume'] or
                any(stage[k]<previous[k] for k in TERMINAL)):
            raise ValueError('Non-nested thresholds')
        previous=stage
        if threshold==125 and (stage['low_volume']!=valid-totals['pass125'] or
                stage!=Counter(report['skipped']) or stage['quoted']!=report['events']):
            raise ValueError('Reference probe mismatch')
        if threshold==0 and (stage['low_volume'] or any(stage[k]!=totals[k] for k in TERMINAL)):
            raise ValueError('Zero-threshold block mismatch')
        # Proxy endpoints missing is an aggregate subset of missing-market
        # stops at threshold zero. At any higher level the overlap is bounded,
        # but not point-identified; do not assume which proxy or other causes.
        market=stage['missing_market'];all_market=totals['missing_market'];proxy=totals['missing_proxy']
        lo=max(0,market-(all_market-proxy));hi=min(market,proxy)
        q=sum(stage[k] for k in QUOTED)
        outcome=classify(book); m=metrics(book['trades'],book['net'],outcome['unknown'])
        nf=book.get('portfolio',{}).get('no_fill',0)
        if (type(nf) is not int or nf<0 or m['completed']!=book['completed']
                or m['completed']+m['unknown']+nf>stage['quoted']):
            raise ValueError('Outcome counts exceed quoted setups')
        result[str(threshold)]=dict(expected=expected,volume_valid=valid,volume_pass=valid-stage['low_volume'],
            first_failure=dict(stage),missing_data=sum(stage[k] for k in (*MISSING,'coverage','missing_market')),
            missing_proxy_within_market_bounds=[lo,hi],prequote_keys=q,quoted=stage['quoted'],
            completed=m['completed'],unknown=m['unknown'],no_fill=nf,net_cents=book['net'],
            incremental_prequote_vs_125=q-(result['125']['prequote_keys'] if threshold!=125 else q))
    native={k:base.get(k) for k in ('native_confirmed','native_only','above_125_extra','conflicts','missing_native')}
    return dict(session=day,status=report['status'],through=report['through'],watch=len(watch),
        expected=expected,native=native,levels=result,
        interpretation='First observed terminal stage only, not independently viable candidates. Proxy bounds not DIA attribution; native headroom not repaired prices.')


def review(reports,expected):
    if not expected or expected!=sorted(set(expected)):raise ValueError('Explicit unique chronological dates required')
    for day in expected:date.fromisoformat(day)
    days={};partial={}
    for report in reports:
        day=report['session']
        if day not in expected:raise ValueError('Unexpected session')
        row=inspect(report)
        if row['status']=='partial':
            # Keep latest available diagnostic, never add it to closed totals.
            if day in partial and row['through']==partial[day]['through'] and row!=partial[day]:
                raise ValueError('Conflicting partial record at same cutoff')
            if day not in partial or datetime.fromisoformat(row['through'])>datetime.fromisoformat(partial[day]['through']):
                partial[day]=row
            continue
        if day in days and days[day]!=row:raise ValueError('Conflicting closed records')
        days[day]=row
    pooled={}
    if days:
        for k in map(str,LEVELS):
            rows=[r['levels'][k] for r in days.values()]
            fields=('expected','volume_valid','volume_pass','missing_data','prequote_keys','quoted',
                    'completed','unknown','no_fill','incremental_prequote_vs_125')
            pooled[k]={f:sum(r[f] for r in rows) for f in fields}
            pooled[k]['first_failure']=dict(sum((Counter(r['first_failure']) for r in rows),Counter()))
            pooled[k]['missing_proxy_within_market_bounds']=[sum(r['missing_proxy_within_market_bounds'][j] for r in rows) for j in (0,1)]
            # Counter addition ignores non-positive values; sum signed P&L explicitly.
            pooled[k]['net_cents']={c:sum(r['net_cents'][c] for r in rows) for c in ('0','1','2','3','5')}
    return dict(closed_sessions=sorted(days),missing_closed_sessions=sorted(set(expected)-set(days)),
                sessions=days,partial_sessions={d:r for d,r in partial.items() if d not in days},
                pooled_closed=pooled or None,
                caveat='Sequential first-failure counts on frozen opening watches; a hypothetical removed filter does not establish a trade. Separate from bridge/legacy.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected',required=True,nargs='+')
    p.add_argument('--reports',required=True,nargs='+',type=Path)
    a=p.parse_args()
    print(json.dumps(review([json.loads(f.read_text()) for f in a.reports],a.expected),indent=2))
