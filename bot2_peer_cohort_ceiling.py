"""Prior-only cohort's maximum possible peer repair, from actual boundary margins.

This does not repeat the closed-session stream capacity frontier: it quantifies
the exact *remaining non-cohort deficit* after ideal recovery of the original
26 names in the current partial window, separately for original minute and
existing hybrid range diagnostic. No inferred broad coverage, price or trade.
"""
from bot2_peer_market_review import review
from bot2_data_cohort import rank

METHODS=('original_minute','hybrid_range')

def ceiling(n,c,base,cohort,gate):
    if (any(type(x) is not int for x in (n,c,base,cohort,gate)) or
        not 0<c<n or not 1<=gate<n or not 0<=cohort<=c or
        not 0<=base-cohort<=n-c):
        raise ValueError('invalid disjoint per-boundary support')
    full=gate+1;gain=c-cohort;upper=base+gain
    # A candidate already observed cannot be its own peer. A missing candidate
    # might have enough other peers but cannot have the fully restored own data.
    return dict(original=base,original_cohort=cohort,
        potential_cohort_increment=gain,best_full_market_after_cohort=upper,
        required_distinct_for_all_targets=full,
        additional_noncohort_required=max(0,full-upper),
        impossible_after_perfect_cohort=upper<full,
        already_full=base>=full)

def assess(report,frozen,published):
    check=review(report,frozen,published)
    if check.get('status')!='measured':
        return dict(status='unavailable',reason='validated peer census required')
    data=report['peer_range_recovery']['data'];groups=data['groups']
    n=len(frozen['volumes']);names=rank(frozen);c=len(names)
    if n!=500 or c!=26 or list(report['quality_cohort']['symbols'])!=names:
        raise ValueError('exact frozen 500 and prior-only 26 required')
    out={};gate=data['required_other_peers']
    for method in METHODS:
        u=groups['universe']['alternatives'][method]['boundary_rows']
        q=groups['quality_cohort']['alternatives'][method]['boundary_rows']
        rows=[]
        for x,y in zip(u,q,strict=True):
            if x['time']!=y['time']:raise ValueError('boundary mismatch')
            rows.append(dict(time=x['time'],**ceiling(n,c,x['distinct_observed'],y['distinct_observed'],gate)))
        out[method]=dict(boundaries=len(rows),already_full=sum(x['already_full'] for x in rows),
            impossible_after_perfect_cohort=sum(x['impossible_after_perfect_cohort'] for x in rows),
            possible_new_full=sum(not x['already_full'] and not x['impossible_after_perfect_cohort'] for x in rows),
            ideal_cohort_increment=sum(x['potential_cohort_increment'] for x in rows),
            noncohort_deficit_sum=sum(x['additional_noncohort_required'] for x in rows),
            noncohort_deficit_max=max((x['additional_noncohort_required'] for x in rows),default=None),
            rows=rows)
    return dict(version='bot2_peer_cohort_ceiling_v1',session=report['session'],
        through=report['through'],capture_status=check['capture_status'],methods=out,
        hypothetical_perfect_cohort=True,live_recovery_measured=False,
        original_peer_gate_unchanged=True,admitted_for_execution=False)
