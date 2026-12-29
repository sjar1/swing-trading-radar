"""Offline capacity/latency and prior-only cohort pilot plan; never network.

The 100/minute entry-IP ceiling is not an assigned account budget.
https://open.moomoo.com/api/overview/rate-limit
Actual business limits and observed receipt times control; no automatic retry.
"""
from math import ceil,isfinite
from statistics import median
from hashlib import sha256
import json
from datetime import datetime
from bot2_moomoo_rest_benchmark_review import assess
from bot2_moomoo_readonly import BENCHMARKS
from bot2_ranked_data_challenger import _validate_plan,digest

PACE_SECONDS=1.25
IP_LIMIT_PER_MINUTE=100
CADENCE_SECONDS=300
SIZES=(0,26,100,250,500)

def latency_receipt(receipt):
    r=assess(receipt)
    if r.get('status')!='completed_diagnostic_only':raise ValueError('need complete independently authenticated receipt')
    a=r['rest_receipts'];d=lambda s:datetime.fromisoformat(s)
    benchmark=[(d(x['received_at'])-d(x['requested_at'])).total_seconds() for x in a if x['name'].startswith('round_')]
    if len(benchmark)!=8 or any(not 0<x<=240 for x in benchmark):raise ValueError('bad elapsed times')
    return dict(request_count=len(benchmark),median_seconds=median(benchmark),max_seconds=max(benchmark),
        first_round_seconds=(d(a[4]['received_at'])-d(a[1]['requested_at'])).total_seconds(),
        second_round_seconds=(d(a[8]['received_at'])-d(a[5]['requested_at'])).total_seconds(),
        total_diagnostic_seconds=(d(r['finished_at'])-d(r['started_at'])).total_seconds(),
        time_basis='caller_wall_time_includes_pacing_not_provider_network_latency')

def capacity(latency):
    med=latency['median_seconds'];worst=latency['max_seconds']
    if any(type(x) not in (int,float) or not isfinite(x) or x<=0 for x in (med,worst)) or med>worst:raise ValueError('bad latency')
    rows={}
    for n in SIZES:
        size=n+len(BENCHMARKS)
        floor=(size-1)*PACE_SECONDS # request starts only, no final response assumed
        rows[str(n)]=dict(symbols=size,one_round_requests=size,two_round_requests_with_quota=2*size+2,
            per_minute_if_five_minute_cadence=size/5,minimum_start_span_seconds=floor,
            median_case_round_seconds=size*max(PACE_SECONDS,med),
            observed_max_case_round_seconds=size*max(PACE_SECONDS,worst),
            within_start_span_budget=floor<CADENCE_SECONDS,
            below_entry_ip_ceiling=size/5<IP_LIMIT_PER_MINUTE,
            below_local_pacing_capacity=size/5<=60/PACE_SECONDS,
            live_coverage_inferred=False)
    return dict(rows=rows,provider_entry_ceiling=IP_LIMIT_PER_MINUTE,local_max_starts_per_minute=60/PACE_SECONDS,
        scenario_only=True,actual_business_limit_verified=False,network_calls=0)

def prior_cohort_proposal(plan,receipt):
    """Next separate approval: exact original 26 cohort + four benchmarks
    prioritized. No replacing missing names after observation, no live changes.
    Verify earlier and later label hypotheses, exact same cohort every round,
    same-window missing and revisions, elapsed per-call receipt and freshness.
    """
    _,o,c=_validate_plan(plan)
    names=tuple(plan['original_cohort'])
    if len(names)!=26 or len(set(names))!=26 or not set(names)<=set(plan['ranked']) or set(names)&set(BENCHMARKS):
        raise ValueError('require original exact prior-only 26 cohort')
    if plan['session']!=receipt.get('session'):raise ValueError('session mismatch')
    lat=latency_receipt(receipt);caps=capacity(lat)
    return dict(status='proposal_only',session=plan['session'],frozen_snapshot_id=plan['snapshot_id'],
        original_cohort_sha256=digest(names),benchmark_first=True,roster_sha256=digest(BENCHMARKS+names),
        requested_cohort=26,requested_benchmarks=4,rest_max=62,subscriptions=0,rounds=2,
        minimum_round_separation_seconds=60,request_spacing_seconds=PACE_SECONDS,
        conservative_round_seconds=caps['rows']['26']['observed_max_case_round_seconds'],
        minimum_common_cutoff_lag_seconds=60,absolute_pilot_wall_seconds=420,
        no_retry=True,requires_separate_authorization=True,network_calls=0,admitted_for_execution=False,
        latency=lat,capacity=caps)
