"""Research-only subscription capacity and sharp membership bounds.

No live feed merging: counts are counterfactual direction membership,
not prices, same-provider volume, direction agreement or trading eligibility.
The base is an already authenticated IEX minute-endpoint census. A hypothetical
alternate stream may provide exact aligned directions, with the selected names
fixed from the prior-only ranking. Its actual observations are not present.
"""
from fractions import Fraction
from math import ceil
from bot2_ranked_data_challenger import freeze
from bot2_peer_market_review import review

TIERS=(26,100,150,250)
RATES=(100,99,95)
QUOTA=300
RESERVE=16
BENCHMARKS=4
BOOK_STOCKS=26


def _integer(x,lo,hi):
    return type(x) is int and lo<=x<=hi


def membership_bounds(population, base, selected, alternate):
    """Exact Frechet bounds for a fixed selected subset with unknown base membership.

    Alternate supplies exactly alternate of the selected names.
    Bounds are sharp because base membership can be allocated arbitrarily
    across the fixed selected subset and its complement. No implied agreement.
    """
    if (not _integer(population,0,10000)
        or not _integer(base,0,population)
        or not _integer(selected,0,population)
        or not _integer(alternate,0,selected)):
        raise ValueError('invalid membership margins')
    return max(base,alternate),min(population,base+alternate)


def stratified_bounds(n,c,base,cohort_base,k,cohort_selected,rate):
    """Condition on known disjoint original-cohort and remaining-stock margins.

    Rate is a deterministic sensitivity assumption, separately floored within
    each stratum, NOT a probability or estimate of provider performance.
    """
    if (not _integer(n,2,10000) or not _integer(c,1,n)
        or not _integer(base,0,n) or not _integer(cohort_base,0,c)
        or not _integer(base-cohort_base,0,n-c)
        or not _integer(k,0,n) or not _integer(cohort_selected,0,min(c,k))
        or not _integer(k-cohort_selected,0,n-c)
        or not _integer(rate,0,100)):
        raise ValueError('invalid stratified margins')
    a=cohort_selected*rate//100
    b=(k-cohort_selected)*rate//100
    q=membership_bounds(c,cohort_base,cohort_selected,a)
    r=membership_bounds(n-c,base-cohort_base,k-cohort_selected,b)
    return dict(alternate_directions_assumed=a+b,cohort_assumed=a,remainder_assumed=b,
                union_lower=q[0]+r[0],union_upper=q[1]+r[1],
                added_lower=q[0]+r[0]-base,added_upper=q[1]+r[1]-base)


def target_passes(observed,n,required):
    if not _integer(n,2,10000) or not _integer(required,1,n-1) or not _integer(observed,0,n):
        raise ValueError('invalid target-excluded gate')
    return n if observed>required else n-observed if observed==required else 0


def allocation(stock_bars, available_units=QUOTA):
    """Preserve all benchmark streams, 26 deep books and 16 free units."""
    if not _integer(available_units,0,QUOTA) or not _integer(stock_bars,BOOK_STOCKS,500):
        raise ValueError('invalid allocation')
    units=stock_bars+BENCHMARKS+BOOK_STOCKS+BENCHMARKS
    return dict(stock_bar_streams=stock_bars,benchmark_bar_streams=BENCHMARKS,
                stock_book_streams=BOOK_STOCKS,benchmark_book_streams=BENCHMARKS,
                units=units,remaining=available_units-units,
                feasible=units+RESERVE<=available_units)


def evaluate(report,frozen,published,frozen_published,prior_dates):
    """Analyze one verified regular closed receipt and its same-day prior roster.

    Caller authenticates both ZIP files and publication metadata; peer review
    validates exact per-boundary margins and snapshot identity. This is
    retrospective capacity sensitivity only (no alternative receipt, trades).
    """
    checked=review(report,frozen,published)
    if checked.get('status')!='measured' or checked.get('capture_status')!='closed':
        return dict(status='unavailable',reason='validated closed peer census required')
    plan=freeze(frozen, published=frozen_published,expected_prior=prior_dates)
    n=len(plan['ranked']);cohort=set(plan['original_cohort']);c=len(cohort)
    if n!=500 or c!=26 or set(report['quality_cohort']['symbols'])!=cohort:
        raise ValueError('wrong original universe/cohort')
    groups=report['peer_range_recovery']['data']['groups']
    u=groups['universe']['alternatives']['original_minute']['boundary_rows']
    q=groups['quality_cohort']['alternatives']['original_minute']['boundary_rows']
    if not u or len(u)!=len(q):
        return dict(status='unavailable',reason='missing original per-boundary census')
    required=ceil(Fraction(3,4)*(n-1));full=required+1
    actual=[dict(time=a['time'],base=a['distinct_observed'],cohort_base=b['distinct_observed']) for a,b in zip(u,q,strict=True)]
    tiers={}
    for k in TIERS:
        if len(plan['eligible'])<k:
            tiers[str(k)]={'status':'insufficient_prior_eligible','available':len(plan['eligible'])}
            continue
        ranked=plan['eligible'][:k];cs=len(cohort.intersection(ranked))
        al=allocation(k)
        variants={}
        for rate in RATES:
            rows=[]
            for r in actual:
                bounds=stratified_bounds(n,c,r['base'],r['cohort_base'],k,cs,rate)
                lo,hi=bounds['union_lower'],bounds['union_upper']
                rows.append(dict(**r,**bounds,full_gate_possible=hi>=full,
                    full_gate_guaranteed_under_assumption=lo>=full,
                    target_gate_pass_lower=target_passes(lo,n,required),
                    target_gate_pass_upper=target_passes(hi,n,required),
                    additional_distinct_needed_best=max(0,full-hi),
                    additional_distinct_needed_worst=max(0,full-lo)))
            variants[str(rate)]=dict(boundaries=len(rows),
                full_gate_possible_boundaries=sum(r['full_gate_possible'] for r in rows),
                full_gate_guaranteed_under_assumption_boundaries=sum(r['full_gate_guaranteed_under_assumption'] for r in rows),
                impossible_even_best_overlap=sum(not r['full_gate_possible'] for r in rows),
                target_gate_pass_lower=sum(r['target_gate_pass_lower'] for r in rows),
                target_gate_pass_upper=sum(r['target_gate_pass_upper'] for r in rows),
                additional_distinct_needed_best=sum(r['additional_distinct_needed_best'] for r in rows),
                additional_distinct_needed_worst=sum(r['additional_distinct_needed_worst'] for r in rows),
                min_union_lower=min(r['union_lower'] for r in rows),max_union_upper=max(r['union_upper'] for r in rows),
                rows=rows)
        tiers[str(k)]=dict(status='counterfactual_only',allocation=al,cohort_members=cs,
                           ranked_names=k,scenarios=variants)
    return dict(status='counterfactual_capacity_only',session=report['session'],
        version='stream_capacity_frontier_v1',ranked_sha256=plan['ranked_sha256'],
        boundaries=len(actual),population=n,required_other_peers=required,
        required_distinct_for_all_targets=full,original_minute_directions=sum(r['base'] for r in actual),
        original_cohort_directions=sum(r['cohort_base'] for r in actual),tiers=tiers,
        network_calls=0,admitted_for_execution=False,
        caveat='Per-boundary sharp membership bounds conditional on hypothetical aligned directions; no actual alternate observation, agreement, price or live coverage. Bounds can differ across boundaries; not independent sessions or profit.')
