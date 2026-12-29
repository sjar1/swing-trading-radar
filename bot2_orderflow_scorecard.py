"""Paired read-only outcome review for the locked venue-pressure challenger.

This is NOT an execution simulator. A later separately authorized matched
replay must independently authenticate the original candidate universe,
pre-cutoff features, executable quotes, fills, stateful portfolio allocation,
unchanged guards and outcomes for both arms. Input attestations are required
but not a substitute for actual provenance. No result implies trading approval.
"""
from collections import Counter
from datetime import date, datetime, time, timedelta
import re
from bot2_profit_robustness import COSTS,descriptive,joint,signed
from bot2_crossfeed_asof import _dt
from bot2_moomoo_readonly import NY,BENCHMARKS,code
from bot2_orderflow_challenger import VERSION,STEP

EXPECTED=('2026-12-30','2026-12-31','2027-01-04','2027-01-05','2027-01-06')
FLOW=('unknown_origin_flow','original_timing_requires_original_guards',
      'deferred_observation_unavailable','deferred_confirmation_requires_all_guards',
      'deferred_no_confirmation')
ATTEMPT={'closed','unknown','no_fill'}
CONTROL=ATTEMPT|{'not_allocated','data_unavailable'}
CHALLENGER=CONTROL|{'flow_unknown','vetoed','guard_reject'}
REGIMES=('all_up','all_down','mixed_or_flat','unknown')
MISSING={'unknown','data_unavailable','flow_unknown'}
MIN_COMPLETED=20
MIN_DEFERRALS=5
MIN_DEFERRAL_DAYS=3
MIN_FREQ_NUM=9
MIN_FREQ_DEN=10
ENTRY_SLOTS=26*64
HEX=re.compile(r'^[a-f0-9]{64}$')


def _sha(s):
    return isinstance(s,str) and HEX.fullmatch(s) is not None


def _integer(v,lo=0):
    return type(v) is int and v>=lo


def regime(signs,known_at,decision):
    """Only prior original-provider benchmark directions; no hindsight selector."""
    if not isinstance(signs,dict) or set(signs)!=set(BENCHMARKS):
        raise ValueError('exact four original benchmark directions required')
    if any(v is not None and (type(v) is not int or v not in (-1,0,1)) for v in signs.values()):
        raise ValueError('invalid benchmark direction')
    if known_at is None or not decision-timedelta(minutes=1)<=_dt(known_at)<decision or any(v is None for v in signs.values()):
        return 'unknown'
    vals=tuple(signs.values())
    return 'all_up' if all(v==1 for v in vals) else 'all_down' if all(v==-1 for v in vals) else 'mixed_or_flat'


def _outcome(out,allowed,attempt,session_close,flow=None):
    if not isinstance(out,dict) or out.get('status') not in allowed:
        raise ValueError('unknown outcome category')
    status=out['status']
    if flow in ('unknown_origin_flow','deferred_observation_unavailable') and status!='flow_unknown':
        raise ValueError('unobserved flow cannot become a filled or profitable veto')
    if flow=='deferred_no_confirmation' and status!='vetoed':
        raise ValueError('unconfirmed deferred signal not allowed')
    if flow in ('original_timing_requires_original_guards','deferred_confirmation_requires_all_guards') and status in ('flow_unknown','vetoed'):
        raise ValueError('wrong flow decision attribution')
    if status in ATTEMPT:
        if (_dt(out['attempt_at'])!=attempt or not attempt<session_close or out.get('original_guards_verified') is not True
            or out.get('quote_replay_verified') is not True):
            raise ValueError('attempt not revalidated at exact cutoff')
    elif 'attempt_at' in out:
        raise ValueError('nonattempt has an attempt time')
    if status=='closed':
        q=out.get('qty');n=out.get('net_cents');entry=out.get('entry_price_cents')
        fill,exit=map(_dt,(out['fill_at'],out['exit_at']))
        if (not _integer(q,1) or type(n) is not int or not _integer(entry,1)
                or not attempt<=fill<exit<=session_close or out.get('baseline_costs_included') is not True):
            raise ValueError('invalid closed executable-replay outcome')
    elif any(k in out for k in ('qty','net_cents','entry_price_cents','fill_at','exit_at','baseline_costs_included')):
        raise ValueError('nonclosed outcome must not contain fabricated P&L or fill')
    return out


def _verify(day,r):
    """Authenticate independently first; validate internal scope/chronology next."""
    o=datetime.combine(date.fromisoformat(day),time(9,30),NY)
    c=o+timedelta(minutes=390)
    if (r.get('version')!=VERSION or r.get('mode')!='READ_ONLY_PAIRED_REPLAY'
            or r.get('session')!=day or r.get('status')!='closed' or type(r.get('orders_submitted')) is not int
            or r['orders_submitted']!=0 or not _sha(r.get('frozen_roster_digest'))
            or not _sha(r.get('control_policy_digest')) or not _sha(r.get('guardrail_digest'))
            or not _sha(r.get('paired_data_digest'))
            or not _sha(r.get('candidate_population_digest'))
            or not _dt(r['frozen_at'])<o
            or not _dt(r['published_at'])>=c or _dt(r['published_at']).astimezone(NY).date().isoformat()!=day
            or _dt(r['closed_through'])!=c
            or r.get('candidate_population_complete') is not True
            or r.get('same_candidate_population') is not True
            or r.get('same_data_quote_cost_model') is not True
            or r.get('same_original_guardrails') is not True
            or r.get('portfolio_replayed_independently') is not True):
        raise ValueError('ineligible nonmatched/unverified closed receipt')
    cohort=r.get('cohort')
    rows=r.get('rows')
    if (not isinstance(cohort,list) or len(cohort)!=26 or len(set(cohort))!=26
            or set(cohort)&set(BENCHMARKS) or not isinstance(rows,list)
            or len(rows)>ENTRY_SLOTS or not _integer(r.get('expected_candidates'))
            or len(rows)!=r['expected_candidates']):
        raise ValueError('wrong frozen cohort/candidate population')
    for s in cohort:code(s)
    census=r.get('scan_slot_census')
    if (not isinstance(census,dict) or set(census)!={'eligible','known_rejected','missing_inputs'}
            or not all(_integer(v) for v in census.values()) or sum(census.values())!=ENTRY_SLOTS
            or census['eligible']!=len(rows)):
        raise ValueError('incomplete fixed-cohort decision denominator')
    seen=set();out=[]
    for row in rows:
        if not isinstance(row,dict):raise ValueError('invalid candidate')
        s=row.get('symbol');d=_dt(row['decision']);flow=row.get('flow_status')
        if (s not in cohort or not o+timedelta(minutes=25)<=d<o+timedelta(minutes=345)
                or (d-o)%timedelta(minutes=5) or flow not in FLOW or (s,d) in seen
                or row.get('original_candidate_qualified') is not True or not _sha(row.get('flow_feature_digest'))):
            raise ValueError('invalid or duplicate original eligible slot')
        seen.add((s,d))
        rg=regime(row['original_benchmark_directions'],row.get('regime_known_at'),d)
        b=_outcome(row['control'],CONTROL,d,c)
        delay=flow=='deferred_confirmation_requires_all_guards'
        t=_outcome(row['challenger'],CHALLENGER,d+STEP if delay else d,c,flow)
        out.append((day,s,rg,flow,b,t))
    return out,census


def _arm(rows,index,included,expected):
    statuses=Counter(row[index]['status'] for row in rows)
    trades=[(r[0],r[1],r[index]['net_cents'],r[index]['qty']) for r in rows if r[index]['status']=='closed']
    missing=sum(statuses[k] for k in MISSING)
    d=descriptive(trades,included,missing,expected)
    if d is None:return dict(completed=None,missing=None,no_fill=None,grid=None,descriptive=None,friction_capacity=None),trades
    shares=d['shares'];base=d['grid']['0']['net_cents']
    return dict(completed=len(trades),missing=missing,no_fill=statuses['no_fill'],
                statuses=dict(statuses),grid={k:v['net_cents'] for k,v in d['grid'].items()},
                descriptive=d,stress_concentration=joint(trades),
                friction_capacity=dict(break_even_extra_cents_per_share=base/shares if shares else None,
                    positive_extra_cost_headroom=max(0,base)/shares if shares else None,
                    realized_sample_only=True)),trades


def _compare(rows,included,expected):
    b,bt=_arm(rows,4,included,expected);t,tt=_arm(rows,5,included,expected)
    if not included:return dict(control=b,challenger=t,incremental_grid=None,incremental_joint=None)
    delta=signed(tt,bt);grid={str(k):sum(n-k*q for _,_,n,q in delta) for k in COSTS}
    qty=sum(q for _,_,_,q in delta)
    # Counterfactual fill-price difference only where both independently
    # replayed outcomes closed on the same origin; not inferred for missing.
    paired=[r[5]['entry_price_cents']-r[4]['entry_price_cents'] for r in rows
            if r[3]=='deferred_confirmation_requires_all_guards'
            and r[4]['status']==r[5]['status']=='closed']
    return dict(control=b,challenger=t,incremental_grid=grid,incremental_joint=joint(delta),
                incremental_friction=dict(delta_shares=qty,
                    zero_increment_extra_cents=grid['0']/qty if qty else None,
                    flat_cost_slope=qty==0,strictly_descriptive=True),
                matched_deferred_closed_entry_comparison=dict(pairs=len(paired),
                    mean_challenger_minus_control_entry_cents=sum(paired)/len(paired) if paired else None,
                    lower_entry=sum(v<0 for v in paired),higher_entry=sum(v>0 for v in paired),
                    caveat='Unweighted same-origin filled long entries only; not total execution quality.'))


def _screen(comp,rows,included,missing_scan):
    b,t=comp['control'],comp['challenger']
    deferred=[r for r in rows if r[3].startswith('deferred_')]
    if tuple(included)!=EXPECTED or b['missing'] is None:
        return 'inconclusive_missing_registered_sessions',{}
    if missing_scan or b['missing'] or t['missing']:
        return 'inconclusive_missing_inputs_or_outcomes',{}
    if (min(b['completed'],t['completed'])<MIN_COMPLETED or len(deferred)<MIN_DEFERRALS
            or len({r[0] for r in deferred})<MIN_DEFERRAL_DAYS):
        return 'inconclusive_sample_too_small',{}
    bg=b['descriptive']['grid']['2'];tg=t['descriptive']['grid']['2'];j=comp['incremental_joint']
    absolute=t['stress_concentration']
    checks=dict(frequency_floor=t['completed']*MIN_FREQ_DEN>=b['completed']*MIN_FREQ_NUM,
        positive_increment_baseline=comp['incremental_grid']['0']>0,
        positive_increment_primary=comp['incremental_grid']['2']>0,
        positive_absolute_primary=t['grid']['2']>0,
        improves_stressed_net_per_trade=tg['net_per_trade_cents']>bg['net_per_trade_cents'],
        no_increase_in_realized_daily_drawdown=tg['realized_close_drawdown_cents']<=bg['realized_close_drawdown_cents'],
        no_increase_no_fill=t['no_fill']<=b['no_fill'],
        positive_increment_without_best_day_and_symbol=all(j.get(k) is not None and j[k]>0
            for k in ('without_best_symbol','without_best_day','without_both','worst_joint_remaining')),
        positive_absolute_without_best_day_and_symbol=all(absolute.get(k) is not None and absolute[k]>0
            for k in ('without_best_symbol','without_best_day','without_both','worst_joint_remaining')))
    return ('screen_pass_requires_independent_followup' if all(checks.values()) else 'screen_rejected'),checks


def report(receipts):
    """Fixed first five expected independent regular dates, no replacements."""
    if not isinstance(receipts,(list,tuple)) or len(receipts)>20:raise ValueError('unbounded receipt set')
    seen={};partials=set();rows=[];config=None;scan=Counter()
    for r in receipts:
        if not isinstance(r,dict) or r.get('session') not in EXPECTED:
            raise ValueError('outside registered evaluation dates')
        d=r['session']
        if r.get('status')=='partial':
            partials.add(d);continue
        if d in seen:raise ValueError('duplicate closed session must be resolved independently')
        current,census=_verify(d,r);scan.update(census)
        fingerprint=(r['control_policy_digest'],r['guardrail_digest'])
        if config is not None and config!=fingerprint:raise ValueError('changed reference or risk configuration')
        config=fingerprint;seen[d]=current;rows.extend(current)
    included=sorted(seen)
    comp=_compare(rows,included,list(EXPECTED))
    status,checks=_screen(comp,rows,included,scan['missing_inputs'])
    return dict(schema=VERSION,registered_days=list(EXPECTED),validated_closed_days=included,
                missing_closed_days=sorted(set(EXPECTED)-set(included)),
                partial_only=sorted(partials-set(included)),candidate_counts=dict(Counter(r[3] for r in rows)),
                candidate_count=len(rows),scan_slot_census=dict(scan),
                registered_scan_slots=ENTRY_SLOTS*len(EXPECTED),closed_scan_slots=ENTRY_SLOTS*len(included),
                missing_registered_scan_slots=ENTRY_SLOTS*(len(EXPECTED)-len(included)),
                comparison=comp,
                regime_descriptive={g:_compare([r for r in rows if r[2]==g],included,list(EXPECTED)) for g in REGIMES},
                status=status,screen_checks=checks,
                fixed_core_holdout_modified=False,discovery_parameter_variants=1,
                execution_admitted=False,orders_submitted=0)
