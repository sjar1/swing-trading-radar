"""Research-only DIA/four-benchmark gap recovery and third-source reference audit.

Three matched aggregate margins bound potential coverage, not exact recovered
bars. The actual-timestamp diagnostic never outputs a combined price series,
uses a previous day's price, joins endpoints from different providers, or
admits delayed SIP as live input. Moomoo label hypotheses remain separate.
"""
from collections import Counter
from datetime import timedelta
from bot2_crossfeed_asof import _index, _at, _window, M, DELAYS, PRICE_TOL
from bot2_crossfeed_peer_agreement import MODES
from bot2_moomoo_readonly import BENCHMARKS
from bot2_moomoo_coverage_review import complement_bounds, review_cohort

BAD = {'invalid_latest_price', 'conflicting_revision'}
PARTS = ('both_missing', 'iex_only', 'moomoo_only', 'both_agree',
         'cross_source_conflict', 'invalid_source_revision')
REF_PARTS = ('agree', 'disagree', 'unknown', 'not_mature')
USABLE = {'iex_only', 'moomoo_only', 'both_agree'}


def three_source_bounds(n, iex, moomoo, sip):
    """Sharp integer bounds across unknown same-minute membership.

    Frozen common denominator. SIP is a retrospective reference, never live.
    Even non-overlapping counts do not establish valid same-minute prices.
    """
    if type(n) is not int or n < 1 or any(type(x) is not int or not 0 <= x <= n
                                           for x in (iex, moomoo, sip)):
        raise ValueError('invalid common-window counts')
    pair = complement_bounds(n, iex, moomoo)
    lo, hi = max(iex, moomoo, sip), min(n, iex + moomoo + sip)
    return dict(expected=n, iex=iex, moomoo=moomoo, delayed_sip=sip,
                two_source_union=[pair['union_min'], pair['union_max']],
                moomoo_increment=[pair['new_min'], pair['new_max']],
                residual_after_two=[n-pair['union_max'], n-pair['union_min']],
                sip_only_increment=[max(0, sip-min(n, iex+moomoo)), min(sip, n-max(iex,moomoo))],
                three_source_union=[lo,hi], residual_after_three=[n-hi,n-lo],
                all_three_overlap=[max(0,iex+moomoo+sip-2*n),min(iex,moomoo,sip)])


def aggregate_review(pilot, ref, previous, frozen_raw):
    """Use the existing validated retrospective Moomoo/common-reference receipts.

    Caller authenticates archives, publication and frozen provenance. Sum
    disjoint per-symbol bounds for the four benchmarks, not pooled margins.
    """
    review = review_cohort(pilot, ref, previous, frozen_raw)
    n = review['cohort']['expected_minutes']//26
    if not n or not all(all(r['same_count_by_label'].values())
                        for r in review['benchmarks'].values()):
        raise ValueError('same-day benchmark count replication not established')
    groups = {}
    for label in ('open_label','close_label'):
        rows = {s:three_source_bounds(n,v['iex'],v['moomoo'][label],v['sip'])
                for s,v in review['benchmarks'].items()}
        sums = {k:[sum(v[k][j] for v in rows.values()) for j in (0,1)]
                for k in ('two_source_union','moomoo_increment','residual_after_two',
                          'sip_only_increment','three_source_union','residual_after_three',
                          'all_three_overlap')}
        groups[label] = dict(benchmarks=rows,all_four=dict(expected=4*n,**sums))
    return dict(schema='bot2_benchmark_gap_margins_v1',session=review['session'],
                expected_per_symbol=n,by_label=groups,independent_sessions=1,
                live_gap_recovery_measured=False,delayed_sip_live_substitution=False,
                price_membership_known=False,execution_admitted=False,orders_submitted=0)


def _agree(x,y):
    return all(abs(a-b)<=PRICE_TOL for a,b in zip(x,y,strict=True))


def _pick(x,y,agree):
    """Diagnostic provenance only: no mixed-source value; veto invalid revisions."""
    if x[0] in BAD or y[0] in BAD:return 'invalid_source_revision',None
    a,b=x[1],y[1]
    if a is None and b is None:return 'both_missing',None
    if b is None:return 'iex_only',a
    if a is None:return 'moomoo_only',b
    if agree(a,b):return 'both_agree',a
    return 'cross_source_conflict',None


def _ref(candidate, reference, mature, agree):
    if not mature:return 'not_mature'
    if reference is None:return 'unknown'
    return 'agree' if agree(candidate,reference) else 'disagree'


def _sequence(index,source,mode,symbol,o,d,cutoff):
    return [_at(index,source,symbol,o+i*M,mode,cutoff) for i in range((d-o)//M)]


def _direction(rows):
    # Same-source endpoints exactly d-16m and d-1m. A split pair is missing.
    a,b=rows[-16],rows[-1]
    if a[0] in BAD or b[0] in BAD:return 'invalid_latest_price',None
    if a[1] is None or b[1] is None:return 'missing_asof',None
    p,q=a[1][3],b[1][3]
    return 'direction',(q>p)-(q<p)


def _partition(a,b,sip,maturity):
    counts=Counter(); added=Counter(); base_ref=Counter(); avail=0; unresolved=0; third_only=0
    for x,y,z,m in zip(a,b,sip,maturity,strict=True):
        label,val=_pick(x,y,_agree)
        counts[label]+=1
        avail+=int(m and z[1] is not None)
        if x[1] is not None:
            base_ref[_ref(x[1],z[1],m,_agree)]+=1
        if label=='moomoo_only':
            added[_ref(val,z[1],m,_agree)]+=1
        if label not in USABLE and m and z[1] is not None:unresolved+=1
        if label=='both_missing' and m and z[1] is not None:third_only+=1
    present=sum(x[1] is not None for x in a)
    accepted=sum(counts[k] for k in USABLE)
    return dict(expected=len(a),iex_price_present=present,
                moomoo_price_present=sum(y[1] is not None for y in b),
                partition={k:counts[k] for k in PARTS},
                potential_price_support_diagnostic=accepted,
                increment_diagnostic=accepted-present,
                alternate_only_reference={k:added[k] for k in REF_PARTS},
                original_present_reference={k:base_ref[k] for k in REF_PARTS},
                reference_mature_minutes=sum(maturity),reference_observed_minutes=avail,
                unresolved_with_delayed_reference=unresolved,
                both_missing_with_delayed_reference=third_only)


def review_asof(records,opening,closing,audit_at,decisions):
    """Four benchmark, 12 predeclared timestamp/delay combinations.

    SIP maturity is >=20 minutes after each bar end; comparison uses actual
    later revision/receipt at audit cutoff. Decision direction uses mature SIP
    only 20 minutes after decision. No actual strategy eligibility is implied.
    """
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    if any(d<o+25*M for d in ds):raise ValueError('original decision history required')
    idx,timing=_index(records,set(BENCHMARKS),o,c,a)
    entries=[]
    for d in ds:
        row={'decision':d.isoformat(),'delays':{}}
        mature=[a>=o+(i+1)*M+20*M for i in range((d-o)//M)]
        ref={s:_sequence(idx,'sip','open',s,o,d,a) for s in BENCHMARKS}
        ref_direction_mature=a>=d+20*M
        for lag in DELAYS:
            cut=d+timedelta(seconds=lag)
            if cut>min(a,c):
                row['delays'][str(lag)]=dict(status='unavailable_cutoff_not_observed')
                continue
            base={s:_sequence(idx,'iex','open',s,o,d,cut) for s in BENCHMARKS}
            variants={}
            for src,mode in MODES:
                out={}
                for s in BENCHMARKS:
                    mm=_sequence(idx,src,mode,s,o,d,cut)
                    x,y,z=_direction(base[s]),_direction(mm),_direction(ref[s])
                    label,val=_pick(x,y,lambda p,q:p==q)
                    direction_ref=_ref(val,z[1],ref_direction_mature,lambda p,q:p==q) if label in USABLE else 'not_admitted_diagnostic'
                    result=_partition(base[s],mm,ref[s],mature)
                    result['same_source_direction']=dict(iex_pair=x[1] is not None,moomoo_pair=y[1] is not None,
                        status=label,delayed_reference=direction_ref,
                        reference_pair_observed=ref_direction_mature and z[1] is not None)
                    out[s]=result
                dirs=[v['same_source_direction'] for v in out.values()]
                i=all(v['iex_pair'] for v in dirs)
                comp=all(v['status'] in USABLE for v in dirs)
                variants[src+'/'+mode]=dict(benchmarks=out,
                    all_four_original_directions=i,all_four_diagnostic_directions=comp,
                    new_all_four_diagnostic=comp and not i,lost_all_four_diagnostic=i and not comp,
                    all_four_later_reference_agree=comp and all(v['delayed_reference']=='agree' for v in dirs),
                    any_completed_direction_ref_disagrees=any(v['delayed_reference']=='disagree' for v in dirs),
                    any_completed_direction_ref_unknown=any(v['delayed_reference'] in ('unknown','not_mature') for v in dirs))
            row['delays'][str(lag)]=dict(status='diagnostic_only',cutoff=cut.isoformat(),hypotheses=variants)
        entries.append(row)
    return dict(schema='bot2_benchmark_gap_asof_v1',timing=timing,entries=entries,
                finality_verified=False,label_semantics_verified=False,
                prices_or_volumes_merged=False,cross_source_endpoint_pair=False,
                delayed_sip_live_substitution=False,execution_admitted=False,
                orders_submitted=0)
