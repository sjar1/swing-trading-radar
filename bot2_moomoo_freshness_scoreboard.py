"""Offline post-run scorecard: correction opportunity, not trading admission.

Measure whether inspecting newest improves actual-time candidate coverage,
whether later same-source evidence is stable, whether independent IEX quotes
are fresh and whether later OHLC reference agrees. All are separate gates.
"""
from bot2_moomoo_freshness_review import assess,GROUPS
from bot2_moomoo_freshness_pilot import DELAYS,BENCHMARKS,ROSTER

PRIMARY=(0,2,5)

def summarize(receipt):
    r=assess(receipt)
    result=dict(session=r['session'],status=r['status'],decision_cutoff=r.get('decision_cutoff'),
        moomoo_attempted=r['moomoo_attempted'],alpaca_attempted=r['alpaca_attempted'],
        independent_sessions=0,admitted_for_execution=False,orders_submitted=0,
        label_semantics_verified=False,fullmarket_peer_coverage_verified=False)
    if not r.get('results'):return result
    result['modes']={}
    for mode,content in r['results'].items():
        rows=content['symbols'];out={}
        for delay in DELAYS:
            k=str(delay);z={}
            for s in ROSTER:
                x=rows[s];v=x['delays'][k]
                now=v['candidate_available']
                stable=v['later_stable_candidate']
                quote=v['quote_within_5s']
                old=v['previous_filter_available']
                full5=x['stable_latest5']==5
                full22=x['stable_latest22']==22
                ref=x['first_target_vs_mature_sip']=='agree'
                # Strict later confirmation is a *retrospective* diagnostic,
                # NEVER something known at the original decision.
                z[s]=dict(candidate=now,old_candidate=old,newest_increment=now and not old,
                    stable=stable,stable_newest_increment=stable and not old,
                    joint_quote=stable and quote,stable5_quote=stable and quote and full5,
                    stable22_quote=stable and quote and full22,
                    strict_later_reference_target=stable and quote and full22 and ref,
                    missing_or_late=not now,unstable_or_unconfirmed=now and not stable,
                    absent_fresh_quote=stable and not quote,iex_candidate=v['iex_minute_available'])
            def agg(names):
                return {k:sum(z[s][k] for s in names) for k in next(iter(z.values()))}
            groups={g:agg(names) for g,names in GROUPS.items()}
            result['modes'].setdefault(mode,{})[k]=dict(groups=groups,
                all_benchmarks_candidate=groups['benchmarks']['candidate']==len(BENCHMARKS),
                all_benchmarks_stable_quote=groups['benchmarks']['joint_quote']==len(BENCHMARKS),
                all_benchmarks_strict_reference=groups['benchmarks']['strict_later_reference_target']==len(BENCHMARKS),
                is_primary_delay=delay in PRIMARY)
    return result
