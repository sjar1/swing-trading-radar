"""Bot 2 offline-only, prior-frozen reliability ladder and snapshot refill plan.

No networking, credentials, orders, strategy admission or change to the original
500-name / 26-name controls. A recent multi-field snapshot is not an executable
quote. Only historical positive native-volume availability is ranked here.
"""
from collections import Counter
from datetime import timedelta
from hashlib import sha256
import json
from bot2_data_cohort import positive, next_coverage, rank as original_rank
from bot2_data_confidence import timestamp, snapshot_id
from bot2_cohort_lineage import audit_snapshot, REGULAR_BINS
from bot2_moomoo_readonly import BENCHMARKS, code, snapshot_receipt, _ms

VERSION='ranked_data_ladder_v1'
TARGET=250
INITIAL=396              # one provider batch: 396 stocks + four benchmarks
DEEP=26
RECENT_SECONDS=30       # diagnostic snapshot freshness; never BBO freshness
PROVIDER_LIMIT=300
HEADROOM=16
SIZES=(26,100,150,250,350,500)
FRESH='recent_snapshot_unverified_bbo_age'


def digest(names):
    return sha256(json.dumps(list(names),separators=(',',':')).encode()).hexdigest()


def freeze(snapshot, published, expected_prior):
    """Exact published pre-open evidence; rank worst-day first; no current data."""
    meta=audit_snapshot(snapshot,published,expected_prior)
    if not meta['regular'] or meta['symbols']!=500 or set(snapshot['volumes'])&set(BENCHMARKS):
        raise ValueError('Require exact regular-session frozen 500-stock input')
    scores={}
    for s,h in snapshot['volumes'].items():
        code(s)
        opening=sum(positive(d[0]) for d in h)
        daily=[sum(positive(d[j]) for j in REGULAR_BINS) for d in h]
        full=[sum(positive(v) for v in d) for d in h]
        # Keep the earlier cohort opening-history criterion; unknowns cannot
        # become qualified reserve entries. All 500 remain control/context.
        scores[s]=(opening>=12,min(daily),sum(daily),min(full),sum(full),opening)
    ordered=tuple(sorted(scores,key=lambda s:(*(-int(x) for x in scores[s]),s)))
    eligible=tuple(s for s in ordered if scores[s][0])
    return dict(version=VERSION,session=meta['session'],snapshot_id=meta['snapshot_id'],
                selection_published=meta['published'],opening=snapshot['window']['open'],
                closing=snapshot['window']['close'],prior_dates=meta['prior_dates'],
                ranked=ordered,eligible=eligible,ranked_sha256=digest(ordered),
                eligible_sha256=digest(eligible),original_cohort=tuple(original_rank(snapshot)))


def _validate_plan(plan):
    ranked=tuple(plan['ranked']);eligible=tuple(plan['eligible'])
    o,c=timestamp(plan['opening']),timestamp(plan['closing'])
    if (plan['version']!=VERSION or len(ranked)!=500 or len(set(ranked))!=500 or
        set(ranked)&set(BENCHMARKS) or ranked[:len(eligible)]!=eligible or
        digest(ranked)!=plan['ranked_sha256'] or digest(eligible)!=plan['eligible_sha256'] or
        c-o!=timedelta(minutes=390) or timestamp(plan['selection_published'])>=o or
        o.date().isoformat()!=plan['session']):
        raise ValueError('Invalid frozen challenger plan')
    return eligible,o,c


def batches(plan):
    names,_,_=_validate_plan(plan)
    # Query only prior-eligible candidates, never expand beyond the 500 roster.
    return (names[:INITIAL]+BENCHMARKS,names[INITIAL:])


def coverage_bound(population, supported, sampled):
    """Sharp count-only bounds, not a distribution or a forecast."""
    if any(type(x) is not int for x in (population,supported,sampled)) or not (
            0<=supported<=population and 0<=sampled<=population):
        raise ValueError('Invalid coverage population')
    return dict(lower=max(0,supported-(population-sampled)),upper=min(sampled,supported))


def select_snapshot_pool(plan, receipts, cutoff):
    """Pure diagnostic selection, with exact chronological requested batches.
    Each receipt = {requested, received_at, payload}; payload held only in memory.
    First batch plus at most one reserve batch. A new cutoff rechecks age on BOTH
    batches, never refreshes earlier quotes with later values. Missing is missing.
    """
    eligible,o,c=_validate_plan(plan);t=timestamp(cutoff)
    if not o<t<c:raise ValueError('Require regular-session decision cutoff')
    planned=batches(plan)
    if len(receipts) not in (1,2) or len(receipts)==2 and not planned[1]:
        raise ValueError('Invalid bounded receipt count')
    statuses={}; ages={}; prior=None
    for i,r in enumerate(receipts):
        a=timestamp(r['received_at']);names=tuple(r['requested'])
        if names!=planned[i] or not o<=a<t or prior is not None and a<=prior:
            raise ValueError('Batch mismatch, late or nonchronological receipt')
        prior=a
        observed=snapshot_receipt(r['payload'],names,o,c,a,recent_seconds=RECENT_SECONDS,internal_symbol_statuses=True)
        at_cutoff=snapshot_receipt(r['payload'],names,o,c,t,recent_seconds=RECENT_SECONDS,internal_symbol_statuses=True)
        if (observed.get('status')!='diagnostic_only' or at_cutoff.get('status')!='diagnostic_only' or
                observed.get('unexpected_rows') or at_cutoff.get('unexpected_rows')):
            statuses.update({s:'unavailable_batch' for s in names});continue
        # Only already-validated unique rows may provide a snapshot age.
        stamps={item['code']:_ms(item.get('update_time')) for item in r['payload']['data']['snapshot_list']
                if isinstance(item,dict) and isinstance(item.get('code'),str)}
        for s in names:
            first=observed['_symbol_statuses'][s];last=at_cutoff['_symbol_statuses'][s]
            statuses[s]=last if first==FRESH else first
            if statuses[s]==FRESH:
                ages[s]=(t-stamps[code(s)]).total_seconds()
    available=[s for s in eligible if statuses.get(s)==FRESH]
    selected=tuple(available[:TARGET])
    # Benchmark check is explicit; current snapshots do not establish minutes or
    # independently-timed BBO. No best-symbol/day outcome or admission.
    benchmarks={s:statuses.get(s,'unrequested') for s in BENCHMARKS}
    counts=Counter(statuses.get(s,'unrequested') for s in eligible)
    return dict(version=VERSION,cutoff=t.isoformat(),snapshot_id=plan['snapshot_id'],
                prior_eligible=len(eligible),prior_ineligible=500-len(eligible),
                target=TARGET,selected=selected,selected_sha256=digest(selected),
                selected_count=len(selected),shortfall=TARGET-len(selected),
                selected_from_reserve=sum(s in planned[1] for s in selected),
                snapshot_status_counts=dict(counts),benchmarks=benchmarks,
                eligible_snapshot_age_counts={str(sec):sum(ages.get(s,float('inf'))<=sec for s in eligible) for sec in (5,15,30)},
                selected_snapshot_age_counts={str(sec):sum(ages.get(s,float('inf'))<=sec for s in selected) for sec in (5,15,30)},
                benchmark_snapshot_age_counts={str(sec):sum(ages.get(s,float('inf'))<=sec for s in BENCHMARKS) for sec in (5,15,30)},
                need_reserve=len(receipts)==1 and len(selected)<TARGET and bool(planned[1]),
                independent_bbo=0,admitted_for_execution=False)


def stream_plan(plan, selection, available_units, *, stage=26):
    """Compute a bounded offline subscription proposal only, no messages sent.
    Full tier: 250+4 regular 1m K-lines, 26+4 order-book streams; 284 units.
    Quota is shared; leave 16 unallocated and never allocate unverified names.
    Start with stage 26 (<=60 units); 100, 150 and 250 require separate
    empirical reliability gates. This function only computes a plan.
    """
    eligible,_,_=_validate_plan(plan)
    names=tuple(selection['selected'])
    if (selection.get('version')!=VERSION or selection.get('snapshot_id')!=plan['snapshot_id'] or
        selection.get('admitted_for_execution') is not False or len(names)>TARGET or
        len(names)!=len(set(names)) or not set(names)<=set(eligible) or
        tuple(s for s in eligible if s in set(names))!=names or
        selection.get('selected_sha256')!=digest(names) or selection.get('selected_count')!=len(names)):
        raise ValueError('Invalid diagnostic selection')
    if type(available_units) is not int or not 0<=available_units<=PROVIDER_LIMIT:
        raise ValueError('Require independently verified bounded available quota')
    # Do not propose stream allocation without all four benchmark snapshot
    # context records, even though they are not live execution proof.
    if set(selection.get('benchmarks',{}))!=set(BENCHMARKS) or any(
            s!=FRESH for s in selection['benchmarks'].values()):
        return dict(status='benchmark_snapshot_incomplete',allocated=0,network_calls=0)
    # No silent reconfiguration: if real quota is less than desired, calculate
    # bounded smaller coverage, disclose shortfall, and reserve headroom.
    budget=max(0,available_units-HEADROOM)
    if type(stage) is not int or stage not in (26,100,150,250):
        raise ValueError('Invalid prospective stream stage')
    desired=stage
    count=min(desired,len(names))
    while count>=0 and count+len(BENCHMARKS)+min(count,DEEP)+len(BENCHMARKS)>budget:
        count-=1
    if count<=0:
        return dict(status='insufficient_quota_or_names',allocated=0,network_calls=0)
    stocks=names[:count];deep=stocks[:DEEP]
    bars=stocks+BENCHMARKS;books=deep+BENCHMARKS
    return dict(status='proposal_only',stock_minute_count=len(stocks),stock_book_count=len(deep),
                gap_to_requested_stock_count=desired-len(stocks),benchmark_count=4,
                allocated=len(bars)+len(books),remaining=available_units-len(bars)-len(books),
                bar_roster_sha256=digest(bars),book_roster_sha256=digest(books),
                kline=[dict(symbol=code(s),period='1m',adjust='none') for s in bars],
                order_book=[code(s) for s in books],network_calls=0,admitted_for_execution=False)


def compare_next(source,later,source_pub,later_pub,source_dates,later_dates):
    """Exploratory retrospective native-volume coverage, not minute/BBO/P&L."""
    plan=freeze(source,source_pub,source_dates)
    m=audit_snapshot(later,later_pub,later_dates)
    if (m['symbols']!=500 or m['session']<=plan['session'] or
            later['prior'][-1][:10]!=plan['session']):
        raise ValueError('Require subsequent archive with source as last full day')
    groups={}
    for n in SIZES:
        names=plan['ranked'] if n==500 else plan['eligible'][:n]
        if len(names)!=n:
            groups[str(n)]=dict(status='insufficient_prior_eligible',available=len(names));continue
        groups[str(n)]=next_coverage(source,later,names)
        x=groups[str(n)];x['observed_fraction_of_expected']=x['present']/x['expected_blocks']
    groups['original26']=next_coverage(source,later,plan['original_cohort'])
    x=groups['original26'];x['observed_fraction_of_expected']=x['present']/x['expected_blocks']
    return dict(version=VERSION,selection_session=plan['session'],later_archive=m['session'],
                ranked_sha256=plan['ranked_sha256'],eligible=len(plan['eligible']),
                groups=groups,diagnostic_only=True)
