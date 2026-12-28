"""Offline Bot 2 prior-only cohort lineage and tie/window diagnostics.

This audits frozen IEX volume archives, not live quote availability or strategy
eligibility. A regular-window projection on a shortened session is a descriptive
comparison of the same pre-open history, never a replacement selection.
"""
from collections import Counter
from datetime import date, timedelta
from bot2_data_cohort import validate, rank, indices, positive
from bot2_data_confidence import timestamp, snapshot_id

REGULAR_BINS=tuple(range(4,68))


def audit_snapshot(frozen,published,expected_prior):
    """Check exact expected dates and pre-open artifact publication evidence.

    The calendar dates must be supplied from trusted calendar evidence. This
    does not independently authenticate archive bytes or artifact metadata.
    """
    validate(frozen)
    w=frozen['window'];opened=timestamp(w['open']);closed=timestamp(w['close'])
    made=timestamp(frozen['frozen_at']);pub=timestamp(published)
    if (not made<=pub<opened or not timedelta(0)<closed-opened<=timedelta(hours=7)
            or len(expected_prior)!=14 or expected_prior!=sorted(set(expected_prior))
            or any(date.fromisoformat(d).isoformat()!=d for d in expected_prior)
            or [v[:10] for v in frozen['prior']]!=list(expected_prior)
            or any(timestamp(v).hour!=9 or timestamp(v).minute!=30 for v in frozen['prior'])):
        raise ValueError('Frozen chronology or exact prior dates mismatch')
    return dict(session=w['date'],snapshot_id=snapshot_id(frozen),
                frozen_at=made.isoformat(),published=pub.isoformat(),
                prior_dates=list(expected_prior),regular=closed-opened==timedelta(minutes=390),
                symbols=len(frozen['volumes']))


def rank_details(frozen,bins,limit=26):
    """Reconstruct prior-only rank and expose tie multiplicity at the cutoff."""
    validate(frozen)
    bins=list(bins)
    if not bins or bins!=sorted(set(bins)) or any(type(i) is not int or not 0<=i<78 for i in bins):
        raise ValueError('Invalid explicit historical bin set')
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError('Invalid cohort size')
    scores={s:sum(positive(d[j]) for d in h for j in bins)
            for s,h in frozen['volumes'].items() if sum(positive(d[0]) for d in h)>=12}
    ordered=sorted(scores,key=lambda s:(-scores[s],s))
    selected=ordered[:limit]
    cutoff=scores[selected[-1]] if selected else None
    tied=[s for s in ordered if scores[s]==cutoff]
    strict=[s for s in ordered if cutoff is not None and scores[s]>cutoff]
    positive_rows=sum(positive(v) for s in selected for d in frozen['volumes'][s] for v in d)
    return dict(bins=bins,eligible=len(scores),selected=selected,cutoff_score=cutoff,
                perfect_score=14*len(bins),strictly_above_cutoff=len(strict),
                cutoff_tie_names=tied,cutoff_tie_count=len(tied),
                selected_from_tie=len(set(tied)&set(selected)),selection_complete=len(selected)==limit,
                full_history_positive=positive_rows,full_history_expected=14*78*len(selected))


def paired_history(a,b,names=None):
    """Compare exact date/symbol/bin overlap, distinguishing equal absence."""
    validate(a);validate(b)
    if a['window']['date']>=b['window']['date']:
        raise ValueError('Chronological frozen archives required')
    ia={s[:10]:i for i,s in enumerate(a['prior'])}
    ib={s[:10]:i for i,s in enumerate(b['prior'])}
    dates=sorted(set(ia)&set(ib));shared=set(a['volumes'])&set(b['volumes'])
    if names is not None:
        if len(set(names))!=len(names) or not set(names)<=shared:
            raise ValueError('Paired roster must be unique and present on both dates')
        shared=set(names)
    counts=Counter({k:0 for k in ('equal_positive','both_unusable','positive_changed','lost_positive','gained_positive')})
    for s in sorted(shared):
        for d in dates:
            for old,new in zip(a['volumes'][s][ia[d]],b['volumes'][s][ib[d]]):
                po,pn=positive(old),positive(new)
                key=('equal_positive' if old==new else 'positive_changed') if po and pn else (
                    'lost_positive' if po else 'gained_positive' if pn else 'both_unusable')
                counts[key]+=1
    slots=len(shared)*len(dates)*78
    return dict(symbols=len(shared),dates=dates,slots=slots,counts=dict(counts),
                unchanged_usable=counts['equal_positive'],unchanged_unusable=counts['both_unusable'])


def lineage(a,b,a_published,b_published,a_expected,b_expected):
    """Audit chronology and explicitly isolate the ranking-window effect."""
    left=audit_snapshot(a,a_published,a_expected);right=audit_snapshot(b,b_published,b_expected)
    if left['session']>=right['session'] or timestamp(left['published'])>=timestamp(right['frozen_at']):
        raise ValueError('Expected two independently published chronological snapshots')
    ar=rank_details(a,indices(a));br=rank_details(b,indices(b))
    if ar['selected']!=rank(a) or br['selected']!=rank(b):
        raise ValueError('Rank reconstruction disagrees with actual prior-only cohort')
    ac=rank_details(a,REGULAR_BINS);bc=rank_details(b,REGULAR_BINS)
    def compare_rosters(x,y):
        old,new=set(x),set(y)
        return dict(overlap=len(old&new),added=sorted(new-old),removed=sorted(old-new))
    return dict(earlier=left,later=right,actual_rank={'earlier':ar,'later':br},
                regular_window_projection={'earlier':ac,'later':bc},
                universe=compare_rosters(a['volumes'],b['volumes']),
                actual_cohort=compare_rosters(ar['selected'],br['selected']),
                common_regular_window_cohort=compare_rosters(ac['selected'],bc['selected']),
                earlier_window_effect=compare_rosters(ar['selected'],ac['selected']),
                later_window_effect=compare_rosters(br['selected'],bc['selected']),
                paired_iex_history=paired_history(a,b),
                caveat='Historical IEX volume only; matched missing values are not coverage. Common-window projection is descriptive, never a live cohort change. Repeated prior histories are not extra independent sessions or SIP verification.')


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('earlier',type=Path);p.add_argument('later',type=Path)
    p.add_argument('--earlier-published',required=True);p.add_argument('--later-published',required=True)
    p.add_argument('--earlier-prior',required=True,nargs=14);p.add_argument('--later-prior',required=True,nargs=14)
    args=p.parse_args()
    print(json.dumps(lineage(json.loads(args.earlier.read_text()),json.loads(args.later.read_text()),
        args.earlier_published,args.later_published,args.earlier_prior,args.later_prior),allow_nan=False,indent=2))
