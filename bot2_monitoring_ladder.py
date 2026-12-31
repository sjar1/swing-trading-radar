"""Prior-locked monitoring tiers, offline only. No subscription or order API.

500 context, 250 prior-eligible screen, original26 first, then deterministic
prior-only extensions. This is distinct from the fixed expanded strategy.
"""
from bot2_ranked_data_challenger import freeze,digest,HEADROOM,PROVIDER_LIMIT
from bot2_data_cohort import positive,indices,next_coverage
from bot2_moomoo_readonly import BENCHMARKS
from bot2_data_confidence import timestamp

VERSION='monitoring_ladder_v1'
TIERS=(26,50,100,150,250)
BOOK_TARGETS=26


def plan(snapshot,published,prior_dates):
    p=freeze(snapshot,published,prior_dates)
    base=tuple(p['original_cohort']);elig=tuple(p['eligible'])
    if len(base)!=26 or not set(base)<=set(elig):raise ValueError('missing original quality cohort')
    names=base+tuple(s for s in elig if s not in set(base))
    # Do not select current-day available replacements, including on shortage.
    screen=names[:250];groups={}
    for n in TIERS:
        group=screen[:n]
        groups[str(n)]=dict(target=n,names=group,shortfall=n-len(group),sha256=digest(group),
            nominal_units=len(group)+len(BENCHMARKS)+min(len(group),BOOK_TARGETS)+len(BENCHMARKS),
            book_names=group[:BOOK_TARGETS])
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],
        published=p['selection_published'],context_names=tuple(p['ranked']),screen_names=screen,
        eligible_count=len(elig),tiers=groups,active_research_tier=26,
        subscription_authorized=False,execution_admitted=False,network_calls=0)


def capacity(p,available_units):
    """No resize/refill when quota insufficient, report exact whole-tier gap."""
    if (p['version']!=VERSION or type(available_units) is not int or not 0<=available_units<=PROVIDER_LIMIT or
        len(p['context_names'])!=500 or len(set(p['context_names']))!=500 or
        len(p['screen_names'])>250 or len(set(p['screen_names']))!=len(p['screen_names']) or
        not set(p['screen_names'])<=set(p['context_names'])):raise ValueError('invalid quota or plan')
    result={}
    for n in TIERS:
        g=p['tiers'][str(n)];names=tuple(g['names']);units=len(names)+4+min(len(names),26)+4
        if (g['target']!=n or tuple(p['screen_names'][:n])!=names or g['sha256']!=digest(names) or
            g['shortfall']!=n-len(names) or units!=g['nominal_units'] or
            tuple(g['book_names'])!=names[:BOOK_TARGETS]):raise ValueError('altered tier')
        budget=max(0,available_units-HEADROOM)
        result[str(n)]=dict(expected=n,selected=len(names),roster_shortfall=g['shortfall'],planned_units=units,
            quota_shortfall=max(0,units-budget),whole_tier_fits=(g['shortfall']==0 and units<=budget),
            subscription_authorized=False)
    return dict(version=VERSION,quota_available=available_units,unallocated_headroom=HEADROOM,tiers=result,
                network_calls=0,execution_admitted=False)


def prior_support(snapshot,published,prior_dates):
    """Prior positive native volume only, NOT minute, BBO, or trade evidence."""
    p=plan(snapshot,published,prior_dates);bins=indices(snapshot);out={}
    for n in TIERS:
        g=p['tiers'][str(n)];ss=g['names'];hours=[snapshot['volumes'][s] for s in ss]
        total=sum(positive(day[j]) for h in hours for day in h for j in bins)
        full=sum(all(positive(day[j]) for day in h) for h in hours for j in bins)
        out[str(n)]=dict(expected_targets=n,selected=len(ss),missing_targets=g['shortfall'],
            expected_prior_native_blocks=n*14*len(bins),positive_prior_native_blocks=total,
            expected_all14_symbol_blocks=n*len(bins),all14_positive_symbol_blocks=full,
            roster_sha256=g['sha256'])
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],tiers=out,
        prior_native_support_only=True,execution_admitted=False,network_calls=0)


def compare_next(snapshot,published,prior_dates,later,later_published,later_prior_dates):
    """Selection frozen on source day; later native volume availability only."""
    p=plan(snapshot,published,prior_dates);q=freeze(later,later_published,later_prior_dates)
    if q['session']<=p['session'] or later['prior'][-1][:10]!=p['session']:
        raise ValueError('require subsequent archive containing selection session')
    groups={}
    for n in TIERS:
        names=p['tiers'][str(n)]['names']
        if len(names)!=n:groups[str(n)]=dict(status='insufficient_prior_names',available=len(names));continue
        groups[str(n)]=next_coverage(snapshot,later,names)
    return dict(version=VERSION,selection_session=p['session'],later_archive=q['session'],tiers=groups,
        diagnostic_only=True,native_volume_only=True,execution_admitted=False)


def review_series(receipts,expected_sessions):
    """Audit fixed monitoring tiers across explicit independent regular dates.

    Each receipt is (snapshot, published time, trusted 14-date calendar).
    Caller authenticates archive bytes and publication metadata. No market
    transport, adaptive selection, live readiness or trading conclusions.
    Missing archive days and short tiers are unscored, never zero-return days.
    On evaluated days the conservative denominator includes missing roster names.
    """
    from datetime import date
    expected=list(expected_sessions)
    if (not expected or expected!=sorted(set(expected)) or
            any(date.fromisoformat(d).isoformat()!=d for d in expected)):
        raise ValueError('Require explicit unique chronological regular dates')
    entries={}; duplicates=0
    for s,p,dates in receipts:
        meta=freeze(s,p,dates)
        day=meta['session']
        if day in entries:
            old=entries[day]
            if (meta['snapshot_id']!=old[3]['snapshot_id'] or
                    meta['prior_dates']!=old[3]['prior_dates']):
                raise ValueError('Conflicting same-session archive')
            duplicates+=1
            # Choose the earliest authenticated publication, not best coverage.
            if timestamp(meta['selection_published'])>=timestamp(old[3]['selection_published']):continue
        entries[day]=(s,p,dates,meta)
    rows={};missing={}
    for day in expected:
        a=entries.get(day)
        if a is None:
            missing[day]='missing_preopen_selection';continue
        later=[r for k,r in sorted(entries.items()) if k>day and r[3]['prior_dates'][-1]==day]
        if len(later)>1:raise ValueError('Ambiguous subsequent regular archive')
        if not later:
            missing[day]='missing_next_archive';continue
        b=later[0]
        rows[day]=compare_next(*a[:3],*b[:3])
    groups={}
    for tier in map(str,TIERS):
        scored={d:r['tiers'][tier] for d,r in rows.items() if 'expected_blocks' in r['tiers'][tier]}
        unavailable={**missing,**{d:r['tiers'][tier]['status'] for d,r in rows.items() if d not in scored}}
        def fraction(vals):
            denominator=sum(x['expected_blocks'] for x in vals)
            return sum(x['present'] for x in vals)/denominator if denominator else None
        counts={k:sum(r[k] for r in scored.values()) for k in (
            'expected_blocks','present','unobserved_symbol_blocks','missing_matched','missing_symbols',
            'fully_covered_symbols')}
        ordered=sorted(scored,key=lambda d:(scored[d]['present']/scored[d]['expected_blocks'],d))
        best=ordered[-1] if ordered else None
        groups[tier]=dict(**counts,scored_sessions=sorted(scored),unavailable_sessions=unavailable,
            coverage_of_expected=fraction(list(scored.values())),
            worst_day=ordered[0] if ordered else None,best_day=best,
            coverage_excluding_best_day=fraction([r for d,r in scored.items() if d!=best]))
    return dict(version='monitoring_ladder_series_v1',expected_sessions=expected,
        evaluated_sessions=sorted(rows),unavailable_sessions=missing,duplicate_receipts=duplicates,
        days=rows,tiers=groups,native_volume_only=True,execution_admitted=False,network_calls=0)
