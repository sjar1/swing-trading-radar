"""Reporting-only per-session and cumulative view of the registered 24 arms.

Consumes independently admitted holdout receipts (bot2_holdout_intake.admit).
No new strategy tests, selection, or portfolio simulation. Missing sessions and
zero trade samples stay distinct. Strong results are descriptive until the
registered full-family screen is evaluated; no trading permissions.
"""
from bot2_holdout_intake import batch
from bot2_expanded_close import VARIANTS

def _row(v):
    if v['completed'] is None:return dict(status='unavailable',completed=None,unknown=None,no_fill=None,net_cents=None,incremental_cents=None)
    d=v['descriptive'];j=v['absolute_joint'];delta=v['incremental_joint'];g=d['grid']['2']
    status=('inconclusive_missing_outcomes' if v['unknown'] else
            'inconclusive_no_completed_trades' if not v['completed'] else
            'weak_observed_2c_net' if g['net_cents']<=0 else
            'inconclusive_concentrated' if j['worst_joint_remaining'] is None or j['worst_joint_remaining']<=0 else
            'positive_descriptive_only')
    return dict(status=status,completed=v['completed'],unknown=v['unknown'],no_fill=v['no_fill'],
                net_cents=v['net_cents'],incremental_cents=v['incremental_cents'],
                completed_per_closed_day=d['completed_per_closed_day'],
                net_per_trade_cents=v['net_per_trade_cents'],realized_daily_drawdown_cents=g['realized_close_drawdown_cents'],
                extra_primary_cost_cents=g['extra_round_trip_cost_cents'],
                best_symbol=j['best_symbol'],best_day=j['best_day'],
                without_best_symbol=j['without_best_symbol'],without_best_day=j['without_best_day'],
                without_both=j['without_both'],worst_joint_remaining=j['worst_joint_remaining'],
                incremental_without_best_symbol=delta['without_best_symbol'],
                incremental_without_best_day=delta['without_best_day'],
                incremental_worst_joint_remaining=delta['worst_joint_remaining'],
                protocol_status=v['status'])

def scoreboard(items,manifest,day):
    if day not in manifest['regular_evaluation_sessions']:raise ValueError('day not registered')
    # Do not let data from later dates change a previously issued as-of score.
    if any(x['report']['session']>day for x in items):raise ValueError('future session at as-of cutoff')
    by={}
    for item in items:
        d=item['report']['session']
        if d in by and by[d]!=item:raise ValueError('different receipts for same day require separate reconciliation')
        by[d]=item
    cumulative=batch(list(by.values()),manifest)
    daily=batch([by[day]] if day in by else [],manifest)
    if set(cumulative['variants'])!=set(VARIANTS) or set(daily['variants'])!=set(VARIANTS):raise ValueError('changed fixed family')
    return dict(session=day,session_status='validated_closed' if day in daily['closed_sessions'] else 'unavailable',
                registered_revision=cumulative['registered_revision'],primary_extra_cents=2,
                validated_regular_days=len(cumulative['closed_sessions']),registered_days=len(manifest['regular_evaluation_sessions']),
                validated_sessions=cumulative['closed_sessions'],
                missing_due_sessions=[d for d in cumulative['missing_sessions'] if d<=day],
                future_registered_sessions=[d for d in cumulative['missing_sessions'] if d>day],
                family_inference_available=cumulative['family_inference_available'],
                daily={k:_row(v) for k,v in daily['variants'].items()},
                cumulative={k:_row(v) for k,v in cumulative['variants'].items()},
                observed_market_regime='not established by original closed report alone',
                admitted_for_execution=False,
                caveat='Original fixed IEX core only. Missing reports are unavailable, not zero; no-trade is not profit. Realized daily drawdown is not mark-to-market. No winner selection; bridge/legacy/challengers excluded.')
