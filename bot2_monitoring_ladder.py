"""Prior-locked monitoring tiers, offline only. No subscription or order API.

500 context, 250 prior-eligible screen, original26 first, then deterministic
prior-only extensions. This is distinct from the fixed expanded strategy.
"""
from bot2_ranked_data_challenger import freeze,digest,HEADROOM,PROVIDER_LIMIT
from bot2_data_cohort import positive,indices,next_coverage
from bot2_moomoo_readonly import BENCHMARKS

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
