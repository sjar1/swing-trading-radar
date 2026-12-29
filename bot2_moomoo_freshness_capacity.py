"""Offline timing-limit replay using verified earlier 30-name API receipts.

No prices, forecasts, live calls or implicit additional quota. A past
response latency is not evidence of availability at another decision.
"""
from datetime import datetime
from bot2_moomoo_rest_cohort_review import assess
from bot2_moomoo_rest_cohort_pilot import BENCHMARKS,COHORT,ROSTER
from bot2_ranked_data_challenger import _validate_plan,digest
from bot2_moomoo_regular_quote_pool import batch_plan

DELAYS=(0,2,5,15,30,60)

def timing(receipt,plan):
    r=assess(receipt)
    eligible,o,c=_validate_plan(plan)
    if r['status']!='completed_diagnostic_only' or r['session']!=plan['session'] or r['snapshot_id']!=plan['snapshot_id'] or tuple(plan['original_cohort'])!=COHORT:
        raise ValueError('require verified completed earlier receipt and exact roster')
    rt=r['rest_receipts'];t=datetime.fromisoformat
    out={}
    for part in (1,2):
        z=[v for v in rt if v['name'].startswith(f'round_{part}_')]
        if len(z)!=30:raise ValueError('wrong trace')
        start=t(z[0]['requested_at'])
        offsets=[(t(v['received_at'])-start).total_seconds() for v in z]
        out[str(part)]={str(d):dict(benchmark_completions=sum(x<=d for x in offsets[:4]),
            cohort_completions=sum(x<=d for x in offsets[4:]),total_completions=sum(x<=d for x in offsets)) for d in DELAYS}
    h,reserve=batch_plan(plan);prior=eligible[:250]
    return dict(session=r['session'],roster_sha256=r['roster_sha256'],source_receipt_scope='earlier_30_current_kline',
        past_trace_shifted_to_zero_only=True,rounds=out,
        # With 1.25s minimum start spacing and positive network time, at
        # most four starts can complete inside 5s; network slowdowns reduce this.
        nominal_start_span_30_seconds=29*1.25,nominal_start_span_250_plus4_seconds=253*1.25,
        broad_prior_eligible=len(eligible),prior_250_sha256=digest(prior),prior_250_contains_original26=len(set(prior)&set(COHORT)),
        first_batch=len(h),reserve_batch=len(reserve),target=250,
        no_snapshot_freshness_inferred=True,no_minute_freshness_inferred=True,
        no_quote_freshness_inferred=True,network_calls=0,admitted_for_execution=False)
