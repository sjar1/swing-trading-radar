"""Data-quality-only cohort diagnostics. No trading/strategy eligibility.

Choose 26 stocks from an already-frozen IEX universe using historical native
five-minute availability; reserve four of 30 potential stream slots for
benchmarks. Evaluate the next archived session separately. No orders.
"""
from collections import Counter
from datetime import date, datetime, timedelta
from math import isfinite
import argparse
import json
from pathlib import Path


def positive(value):
    return type(value) in (int,float) and isfinite(value) and value>0


def indices(snapshot):
    w=snapshot['window']
    opening,end=map(datetime.fromisoformat,(w['open'],w['entry_end']))
    return [j for j in range(4,78)
            if 5*(j+1)<(end-opening).total_seconds()/60]


def validate(snapshot):
    w=snapshot['window']
    prior=snapshot['prior']
    dates=[datetime.fromisoformat(v) for v in prior]
    opened=datetime.fromisoformat(w['open'])
    frozen=datetime.fromisoformat(snapshot['frozen_at'])
    if (snapshot['feed']!='iex' or len(dates)!=14 or dates!=sorted(dates)
            or len({d.date() for d in dates})!=14 or max(dates)>=opened
            or frozen>=opened or frozen.date()!=opened.date()
            or w['date']!=opened.date().isoformat() or not indices(snapshot)):
        raise ValueError('Invalid chronological IEX snapshot')
    if any(len(history)!=14 or any(len(day)!=78 for day in history)
           for history in snapshot['volumes'].values()):
        raise ValueError('Invalid volume history shape')


def rank(snapshot,limit=26):
    validate(snapshot)
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError('Invalid diagnostic cohort size')
    bins=indices(snapshot)
    scores={}
    for s,h in snapshot['volumes'].items():
        if sum(positive(d[0]) for d in h)>=12:
            scores[s]=sum(positive(d[j]) for d in h for j in bins)
    return sorted(scores,key=lambda s:(-scores[s],s))[:limit]


def next_coverage(source,later,names):
    validate(source);validate(later)
    day=source['window']['date']
    # A full session is present only if later snapshot's latest historical
    # observation is exactly the source session.
    if later['window']['date']<=day or later['prior'][-1][:10]!=day:
        raise ValueError('Expected later snapshot containing source session')
    if len(set(names))!=len(names) or not set(names)<=set(source['volumes']):
        raise ValueError('Invalid frozen cohort')
    bins=indices(source)
    observed=[s for s in names if s in later['volumes']]
    values=[sum(positive(later['volumes'][s][-1][j]) for j in bins) for s in observed]
    expected=len(names)*len(bins); matched=len(observed)*len(bins)
    present=sum(values)
    return dict(symbols=len(names),matched_symbols=len(observed),
                missing_symbols=len(names)-len(observed),expected_blocks=expected,
                matched_blocks=matched,unobserved_symbol_blocks=expected-matched,
                present=present,missing_matched=matched-present,
                matched_fraction=present/matched if matched else None,
                fully_covered_symbols=sum(n==len(bins) for n in values))


def revision_check(a,b):
    validate(a);validate(b)
    if a['window']['date']>=b['window']['date']:
        raise ValueError('Expected chronological snapshots')
    ia={s[:10]:i for i,s in enumerate(a['prior'])}
    ib={s[:10]:i for i,s in enumerate(b['prior'])}
    dates=sorted(set(ia)&set(ib))
    names=sorted(set(a['volumes'])&set(b['volumes']))
    counts=Counter()
    for s in names:
        for d in dates:
            for x,y in zip(a['volumes'][s][ia[d]],b['volumes'][s][ib[d]]):
                if x==y:
                    counts['identical']+=1
                elif positive(x)!=positive(y):
                    counts['presence_changed']+=1
                else:
                    counts['value_changed']+=1
    return dict(common_symbols=len(names),common_dates=len(dates),
                slots=len(names)*len(dates)*78,counts=dict(counts))


def compare(a,b):
    selected=rank(a)
    return dict(selection_session=a['window']['date'],evaluation_snapshot=b['window']['date'],
                rank_method='prior_native_availability_12_opening_sessions_alphabetical_ties',
                cohort=selected,cohort_result=next_coverage(a,b,selected),
                universe_result=next_coverage(a,b,list(a['volumes'])),
                source_first26=next_coverage(a,b,list(a['volumes'])[:26]),
                revision=revision_check(a,b),
                next_diagnostic_cohort=rank(b))


def series(snapshots,expected,limit=26):
    """Evaluate each pre-open roster on its next archive, once per session.

    Explicit dates avoid silently treating a missing snapshot as a zero or
    dropping a day. Symbol membership changes remain unobserved blocks,
    distinct from observed absent bars. Revision checks are pairwise and
    overlapping prior histories are not extra independent sessions.
    """
    if not expected or expected!=sorted(set(expected)):
        raise ValueError('Require explicit chronological unique evaluation dates')
    for day in expected:
        if date.fromisoformat(day).isoformat()!=day:
            raise ValueError('Invalid session date')
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError('Invalid diagnostic cohort size')
    by_day={}
    for snapshot in snapshots:
        validate(snapshot)
        day=snapshot['window']['date']
        if day in by_day and by_day[day]!=snapshot:
            raise ValueError('Conflicting same-session frozen snapshots')
        by_day[day]=snapshot
    def regular(snapshot):
        w=snapshot['window']
        return datetime.fromisoformat(w['close'])-datetime.fromisoformat(w['open'])==timedelta(minutes=390)
    rows={};unavailable={}
    for day in expected:
        if day not in by_day:
            unavailable[day]='missing_preopen_selection'
            continue
        if not regular(by_day[day]):
            unavailable[day]='shortened_source_excluded_regular_archive'
            continue
        candidates=[b for d,b in sorted(by_day.items()) if d>day and b['prior'][-1][:10]==day]
        # A shortened session's pre-open archive can be followed by another
        # archive with the same last full date. Select the earliest available
        # receipt by date, never by coverage; later receipts are revision
        # checks, not new evaluations. A regular intervening session should
        # have advanced the prior calendar and is still an ambiguity.
        if any(regular(b) for b in candidates[:-1]):
            raise ValueError('Ambiguous subsequent archive after regular session')
        if not candidates:
            unavailable[day]='missing_next_archive'
            continue
        a,b=by_day[day],candidates[0]
        roster=rank(a,limit)
        if len(roster)!=limit:
            unavailable[day]='insufficient_prior_cohort_candidates'
            continue
        rows[day]=dict(archive=b['window']['date'],
                       cohort=next_coverage(a,b,roster),
                       universe=next_coverage(a,b,list(a['volumes'])),
                       revision=revision_check(a,b),
                       repeat_archives=[dict(archive=c['window']['date'],
                          revision=revision_check(b,c),
                          cohort=next_coverage(a,c,roster),
                          universe=next_coverage(a,c,list(a['volumes'])))
                          for c in candidates[1:]])
    groups={}
    for label in ('cohort','universe'):
        samples=[r[label] for r in rows.values()]
        fields=('symbols','matched_symbols','missing_symbols','expected_blocks',
                'matched_blocks','unobserved_symbol_blocks','present','missing_matched','fully_covered_symbols')
        totals={k:sum(r[k] for r in samples) for k in fields}
        # Counts of symbol-session slots, not unique ticker names.
        totals['matched_fraction']=totals['present']/totals['matched_blocks'] if totals['matched_blocks'] else None
        totals['observed_fraction_of_expected']=totals['present']/totals['expected_blocks'] if totals['expected_blocks'] else None
        observed=[(r[label]['matched_fraction'],day) for day,r in rows.items()
                  if r[label]['matched_fraction'] is not None]
        totals['worst_observed_session']=min(observed)[1] if observed else None
        groups[label]=totals if samples else None
    return dict(expected_sessions=expected,matched_sessions=sorted(rows),unavailable_sessions=unavailable,
                days=rows,pooled=groups,
                interpretation='Prior-only native volume availability; earliest available subsequent archive per regular session. Repeated archives after shortened sessions are separate revision checks, never additional observations. Missing sessions unscored. Symbol counts are symbol-session slots, not distinct tickers. No minute/quote/strategy or profitability claim.')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('snapshots',nargs='+',type=Path)
    p.add_argument('--expected',nargs='+',help='Explicit evaluation dates for multi-session review')
    a=p.parse_args()
    inputs=[json.loads(f.read_text()) for f in a.snapshots]
    if a.expected:
        result=series(inputs,a.expected)
    elif len(inputs)==2:
        result=compare(*inputs)
    else:
        p.error('Two snapshots or explicit --expected dates required')
    print(json.dumps(result,allow_nan=False))
