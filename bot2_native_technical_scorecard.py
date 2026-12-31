"""Registered native-vs-minute paired closed replay intake, aggregate results.

This does not simulate execution. Only independently authenticated, exact
matched-cohort, portfolio-replayed evidence belongs here; caller must verify
artifact provenance separately. No outcome is synthesized from missing data.
"""
from collections import Counter
from datetime import datetime, date, time, timedelta
import re
from bot2_native_technical_challenger import VERSION, REGULAR_DAYS, COSTS
from bot2_profit_robustness import descriptive, joint, signed
from bot2_crossfeed_asof import _dt,M
from bot2_moomoo_readonly import NY, code, BENCHMARKS

ARMS=('minute_spread_matched','native_5min_confirm')
STATUS={'closed','no_fill','missing_inputs','missing_outcome','known_reject','not_allocated'}
MISSING={'missing_inputs','missing_outcome'}
SLOTS=63
HEX=re.compile(r'^[a-f0-9]{64}$')


def sha(value):
    return isinstance(value,str) and HEX.fullmatch(value) is not None


def validate(r):
    day=r['session']
    o=datetime.combine(date.fromisoformat(day),time(9,30),NY)
    close=o+390*M
    if (day not in REGULAR_DAYS or r.get('version')!=VERSION or r.get('status')!='closed'
        or r.get('mode')!='READ_ONLY_PAIRED_REPLAY' or type(r.get('orders_submitted')) is not int
        or r['orders_submitted']!=0 or _dt(r['frozen_at'])>=o or
        _dt(r['closed_through'])!=close or not close<=_dt(r['published_at'])<close+timedelta(days=1)
        or any(not sha(r.get(k)) for k in ('frozen_digest','policy_digest','guardrail_digest','replay_data_digest'))
        or any(r.get(k) is not True for k in ('exact_same_selection','same_cost_and_risk_controls',
            'independent_stateful_portfolio_replay','source_receipts_verified','outcome_receipts_verified'))):
        raise ValueError('closed authenticated matched evidence required')
    decisions=tuple(o+i*M for i in range(30,345,5))
    anchors=r.get('anchors')
    if not isinstance(anchors,list) or len(anchors)!=SLOTS:
        raise ValueError('missing evaluation anchors')
    out={k:[] for k in ARMS}; counters={k:Counter() for k in ARMS}
    selected=0;unavailable=0
    rows_seen=set()
    for anchor,d in zip(anchors,decisions):
        if _dt(anchor['decision'])!=d:raise ValueError('incorrect decision')
        if anchor.get('status')=='unavailable':
            if 'rows' in anchor or 'selection' in anchor:raise ValueError('invented unavailable selection')
            unavailable+=1;continue
        if anchor.get('status')!='observed':raise ValueError('unknown selection status')
        names=anchor['selection'];rows=anchor['rows']
        if (not isinstance(names,list) or len(names)>50 or len(set(names))!=len(names)
            or set(names)&set(BENCHMARKS) or not isinstance(rows,list) or len(rows)!=len(names)
            or [x['symbol'] for x in rows]!=names or not sha(anchor.get('selection_digest'))):
            raise ValueError('invalid same-target roster')
        from bot2_ranked_data_challenger import digest
        if digest(names)!=anchor['selection_digest']:raise ValueError('selection digest mismatch')
        selected+=len(names)
        for row in rows:
            name=row['symbol'];code(name)
            if (name,d) in rows_seen or set(row['arms'])!=set(ARMS):raise ValueError('duplicate or missing arm')
            rows_seen.add((name,d))
            for k in ARMS:
                a=row['arms'][k];status=a['status']
                if status not in STATUS:raise ValueError('invalid outcome')
                counters[k][status]+=1
                if status=='closed':
                    q=a.get('qty');n=a.get('net_cents')
                    entry,exit=map(_dt,(a['fill_at'],a['exit_at']))
                    if (type(q) is not int or q<=0 or type(n) is not int or not d<=entry<exit<=close
                        or a.get('baseline_costs_included') is not True or a.get('all_guards_verified') is not True):
                        raise ValueError('invalid closed trade')
                    out[k].append((day,name,n,q))
                elif any(f in a for f in ('qty','net_cents','fill_at','exit_at','baseline_costs_included')):
                    raise ValueError('nonclosed row supplies fill or profit')
    if any(sum(v.values())!=selected for v in counters.values()):raise AssertionError('denominator')
    return out,counters,selected,unavailable


def report(receipts):
    if not isinstance(receipts,(list,tuple)) or len(receipts)>10:raise ValueError('bounded receipt set')
    closed=set();partial=set();policy=None;selected=unavailable=0
    arms={k:[] for k in ARMS}; counters={k:Counter() for k in ARMS}
    for r in receipts:
        d=r['session']
        if d not in REGULAR_DAYS:raise ValueError('outside registered days')
        if r.get('status')=='partial':partial.add(d);continue
        if d in closed:raise ValueError('duplicate closed day')
        out,cc,n,u=validate(r)
        identity=(r['policy_digest'],r['guardrail_digest'])
        if policy is not None and identity!=policy:raise ValueError('changed locked configuration')
        policy=identity;closed.add(d);selected+=n;unavailable+=u
        for k in ARMS:arms[k].extend(out[k]);counters[k].update(cc[k])
    days=sorted(closed);metrics={}
    for k in ARMS:
        misses=sum(counters[k][x] for x in MISSING)
        stat=descriptive(arms[k],days,misses,list(REGULAR_DAYS))
        metrics[k]=dict(completed=len(arms[k]) if days else None,missing=misses if days else None,
            no_fill=counters[k]['no_fill'] if days else None,
            counts=dict(counters[k]),descriptive=stat,concentration=joint(arms[k]) if days else None)
    delta=signed(arms[ARMS[1]],arms[ARMS[0]])
    grid={str(k):sum(n-k*q for _,_,n,q in delta) for k in COSTS} if days else None
    j=joint(delta) if days else None
    b,t=(metrics[k] for k in ARMS)
    # A short registered discovery screen only, not a deployment or significance gate.
    complete=(len(days)==len(REGULAR_DAYS) and unavailable==0 and
              all(metrics[k]['missing']==0 for k in ARMS))
    checks={}
    if complete and b['completed'] and t['completed']:
        base=b['descriptive']['grid']['2'];trial=t['descriptive']['grid']['2']
        checks=dict(minimum_trades=min(b['completed'],t['completed'])>=20,
            at_least_control_frequency=t['completed']>=b['completed'],
            positive_increment_0_and_2=grid['0']>0 and grid['2']>0,
            positive_absolute_2=trial['net_cents']>0,
            higher_net_per_trade=trial['net_per_trade_cents']>base['net_per_trade_cents'],
            no_greater_realized_daily_drawdown=trial['realized_close_drawdown_cents']<=base['realized_close_drawdown_cents'],
            no_higher_no_fill_count=t['no_fill']<=b['no_fill'],
            concentration_robust=all((obj.get(key) is not None and obj[key]>0)
                for obj in (j,t['concentration']) for key in ('without_best_symbol','without_best_day','worst_joint_remaining')))
    status=('inconclusive' if not complete or not b['completed'] or not t['completed'] else
            'screen_pass_requires_independent_followup' if all(checks.values()) else 'screen_rejected')
    return dict(version=VERSION,registered_days=list(REGULAR_DAYS),closed_days=days,
                missing_days=sorted(set(REGULAR_DAYS)-closed),partial_only=sorted(partial-closed),
                unavailable_selection_anchors=unavailable,missing_session_anchors=(len(REGULAR_DAYS)-len(days))*SLOTS,
                observed_selected_slots=selected,unselected_capacity=(len(days)*SLOTS-unavailable)*50-selected,
                arms=metrics,incremental_grid_cents=grid,incremental_concentration=j,
                status=status,screen_checks=checks,observed_closed_outcomes_only=True,
                holdout_modified=False,
                execution_admitted=False,orders_submitted=0)
