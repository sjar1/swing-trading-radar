"""Read-only, fixed-family profitability diagnostics; never a trading gate.

Primary 2c extra per share round trip. Existing 24 expanded arms only, one
feed and regular closed sessions, fixed expected dates. Bridge attribution
is a separate partial-window diagnostic; never included in prospective tests.
"""
import argparse
from collections import defaultdict
from datetime import date,datetime,time,timedelta
from itertools import product
import json
import re
from math import sqrt
from pathlib import Path
from zoneinfo import ZoneInfo

import bot2_expanded_close as expanded
import bot2_bridge_window_review as bridge

NY=ZoneInfo('America/New_York')
COSTS=expanded.COSTS
RULES=dict(primary_extra_cents=2,minimum_regular_sessions=20,minimum_completed=20,
           minimum_nonzero_increment_days=10,block_sessions=2,
           maximum_adjusted_p=.05)
BASE='reference'


def stamp(v):
    t=datetime.fromisoformat(v)
    if t.utcoffset() is None:raise ValueError('Aware timestamp required')
    return t


def joint(rows):
    """Remove whole symbol-day union once; do not double-subtract overlap.

    Rows are (day, symbol, signed base net cents, signed shares). Negative
    shares are only used for incremental trial-minus-reference attribution.
    The worst joint removal is an additional sensitivity, not an optimized
    trading rule; positions are not reallocated.
    """
    cells=defaultdict(int)
    for day,s,n,q in rows:
        if type(n) is not int or type(q) is not int or not q or not s:
            raise ValueError('Invalid signed attribution')
        cells[day,s]+=n-2*q
    if not cells or not any(cells.values()):
        return dict(total_stress_cents=sum(cells.values()),best_symbol=None,best_day=None,
                    without_best_symbol=None,without_best_day=None,without_both=None,
                    worst_joint_pair=None,worst_joint_remaining=None)
    by_day=defaultdict(int);by_symbol=defaultdict(int)
    for (d,s),value in cells.items():
        by_day[d]+=value;by_symbol[s]+=value
    total=sum(cells.values())
    best_s=max(sorted(by_symbol),key=by_symbol.get);best_d=max(sorted(by_day),key=by_day.get)
    def without(d,s):return total-by_day[d]-by_symbol[s]+cells.get((d,s),0)
    worst=min((without(d,s),d,s) for d in by_day for s in by_symbol)
    return dict(total_stress_cents=total,best_symbol=best_s,best_day=best_d,
                without_best_symbol=total-by_symbol[best_s],without_best_day=total-by_day[best_d],
                without_both=without(best_d,best_s),
                worst_joint_pair={'day':worst[1],'symbol':worst[2]},worst_joint_remaining=worst[0])


def signed(trial,reference):
    return list(trial)+[(d,s,-n,-q) for d,s,n,q in reference]


def family_max_flip(series,block=2):
    """Exact common block sign randomization, controlling family multiplicity.

    Standardize each arm's summed block differences by their fixed L2 norm,
    then compare with the largest statistic across ALL nonzero arms in every
    common sign flip. This conditional test assumes independently sign-
    exchangeable blocks under the joint null; market dependence may violate
    that assumption. It is diagnostic only, not proof or trading permission.
    """
    if type(block) is not int or block<1 or not series:raise ValueError('Invalid family')
    lengths={len(row) for row in series.values()}
    if len(lengths)!=1:raise ValueError('Unpaired day vectors')
    n=lengths.pop()
    if n<block or n%block or n//block>15:raise ValueError('Complete bounded blocks required')
    matrix={k:[sum(v[i:i+block]) for i in range(0,n,block)] for k,v in series.items()}
    norms={k:sqrt(sum(v*v for v in row)) for k,row in matrix.items()}
    active={k:[v/norms[k] for v in row] for k,row in matrix.items() if norms[k]}
    observed={k:sum(row) for k,row in active.items()}
    exceed={k:0 for k in active};runs=2**(n//block)
    for flip in product((-1,1),repeat=n//block):
        if not active:break
        high=max(sum(a*b for a,b in zip(row,flip)) for row in active.values())
        for k,v in observed.items():
            exceed[k]+=int(high>=v-1e-12)
    return {k:None if k not in active else exceed[k]/runs for k in series}


def _days(expected):
    if not expected or expected!=sorted(set(expected)):
        raise ValueError('Explicit chronological unique session dates required')
    for d in expected:date.fromisoformat(d)


def descriptive(trades,closed_days,unknown,expected_days):
    """Observed realized close-to-close summaries, not marked-to-market risk.

    Each cost grid uses the same executions and share quantities. No-trade
    sessions remain in the frequency denominator but no-trade or missing
    records do not produce an estimate of per-trade profit or drawdown.
    Unknown outcomes or missing sessions leave all metrics observed-only.
    """
    if set(closed_days)-set(expected_days) or len(set(closed_days))!=len(closed_days):
        raise ValueError('Invalid closed-session population')
    if any(d not in closed_days or type(n) is not int or type(q) is not int or q<=0
           for d,_,n,q in trades):
        raise ValueError('Invalid executed ledger')
    if not closed_days:return None
    trade_days={d for d,_,_,_ in trades}
    shares=sum(q for _,_,_,q in trades)
    grid={}
    for cost in COSTS:
        daily={d:0 for d in closed_days}
        for d,_,n,q in trades:daily[d]+=n-cost*q
        balance=peak=max_dd=0
        for d in sorted(closed_days):
            balance+=daily[d];peak=max(peak,balance);max_dd=max(max_dd,peak-balance)
        if balance!=sum(n-cost*q for _,_,n,q in trades):raise ValueError('Net mismatch')
        grid[str(cost)]=dict(
            net_cents=balance,extra_round_trip_cost_cents=cost*shares,
            net_per_trade_cents=balance/len(trades) if trades else None,
            realized_close_drawdown_cents=max_dd if trades else None,
            positive_days=sum(v>0 for v in daily.values()),
            negative_days=sum(v<0 for v in daily.values()),
            flat_days=sum(v==0 for v in daily.values()))
    return dict(closed_days=len(closed_days),expected_days=len(expected_days),
                trade_days=len(trade_days),no_completed_trade_days=len(closed_days)-len(trade_days),
                completed_per_closed_day=len(trades)/len(closed_days),shares=shares,
                reported_outcomes_complete=not unknown and set(closed_days)==set(expected_days),
                nonempty_trade_sample=bool(trades),
                unknown=unknown,grid=grid,
                caveat='Observed closed trades only; end-of-session realized drawdown excludes open-position marks and unobserved outcomes. Report completeness is not data coverage. No additional selection or trading gate.')


def expanded_review(reports,expected,*,prospective=False):
    return _expanded_review(reports,expected,prospective=prospective)


def _expanded_review(reports,expected,*,prospective=False,shortened_bounds=None):
    """No winner selection: reference and every fixed arm reported."""
    _days(expected);days={};partials=set()
    if shortened_bounds is not None and (prospective or len(expected)!=1):
        raise ValueError('Shortened day is descriptive only, one session at a time')
    for r in reports:
        d=r['session']
        if d not in expected or r.get('feed')!='iex' or r.get('policy','original')!='original' or r.get('mode')!='PAPER_DRY_RUN' or r.get('orders_submitted')!=0:
            raise ValueError('Original IEX expanded family only')
        if r['status']=='partial':
            partials.add(d);continue
        if r['status']!='closed':raise ValueError('Unknown status')
        t=stamp(r['through']).astimezone(NY)
        if shortened_bounds is None:
            if t.date().isoformat()!=d or t.time()!=time(15,59):
                raise ValueError('Expected regular closed-session cutoff')
        else:
            opened,closed=shortened_bounds
            if t!=closed-timedelta(minutes=1):
                raise ValueError('Expected shortened closed-session cutoff')
            for book in r['variants'].values():
                for trade in book['closed']:
                    if not opened<=stamp(trade['decision'])<=stamp(trade['exit_minute'])<=t:
                        raise ValueError('Trade outside shortened session')
        a=expanded.audit(r)
        if any(type(v[x]) is not int or v[x]<0 for v in a.values() for x in ('unknown','no_fill')):
            raise ValueError('Invalid outcome counts')
        if d in days and days[d]!=a:raise ValueError('Conflicting closed records')
        days[d]=a
    included=sorted(days);missing=sorted(set(expected)-set(included))
    books={k:[(d,*v) for d in included for v in days[d][k]['trades']] for k in expanded.VARIANTS}
    outcome={};vectors={}
    for k,trades in books.items():
        grid={str(c):sum(n-c*q for _,_,n,q in trades) for c in COSTS} if included else None
        delta=signed(trades,books[BASE])
        increments={str(c):sum(n-c*q for _,_,n,q in delta) for c in COSTS} if included else None
        daily=[sum(n-2*q for d0,_,n,q in delta if d0==d) for d in included]
        if k!=BASE:vectors[k]=daily
        outcome[k]=dict(completed=len(trades) if included else None,
            unknown=sum(days[d][k]['unknown'] for d in included) if included else None,
            no_fill=sum(days[d][k]['no_fill'] for d in included) if included else None,
            net_cents=grid,incremental_cents=increments,net_per_trade_cents=grid['2']/len(trades) if trades else None,
            nonzero_increment_days=sum(v!=0 for v in daily) if included else None,
            positive_increment_days=sum(v>0 for v in daily) if included else None,
            negative_increment_days=sum(v<0 for v in daily) if included else None,
            absolute_joint=joint(trades) if included else None,incremental_joint=joint(delta) if included else None,
            descriptive=descriptive(trades,included,sum(days[d][k]['unknown'] for d in included),expected),
            adjusted_p=None,status='insufficient_or_unavailable')
    ready=(prospective and len(expected)==RULES['minimum_regular_sessions'] and not missing
           and not any(v['unknown'] for v in outcome.values()))
    if ready:
        adjusted=family_max_flip(vectors,RULES['block_sessions'])
    else:adjusted={}
    for k,row in outcome.items():
        if k==BASE:
            row['status']='reference';continue
        p=adjusted.get(k);row['adjusted_p']=p
        if not ready or p is None:
            continue
        a=row['absolute_joint'];b=row['incremental_joint']
        adequate=row['completed']>=RULES['minimum_completed'] and row['nonzero_increment_days']>=RULES['minimum_nonzero_increment_days']
        robust=(a['worst_joint_remaining'] is not None and a['worst_joint_remaining']>0
                and b['worst_joint_remaining'] is not None and b['worst_joint_remaining']>0)
        row['status']='exploratory_evidence_screen_pass' if adequate and robust and p<=RULES['maximum_adjusted_p'] else 'screen_not_met'
    return dict(family='expanded_core',feed='iex',prospective=prospective,expected_sessions=expected,
                shortened_session=shortened_bounds is not None,
                closed_sessions=included,missing_sessions=missing,partial_only=sorted(partials-set(included)),
                family_inference_available=ready and any(v is not None for v in adjusted.values()),rules=RULES,
                variants=dict(sorted(outcome.items())),
                caveat='Observed simulated outcomes only. No selection; no inference on missing dates, unknown outcomes, or retrospective data. Screen is research only, not authorization.')


def prospective_review(reports,manifest):
    if (manifest.get('version')!=1 or manifest.get('family')!='expanded_core' or manifest.get('feed')!='iex'
            or manifest.get('rules')!=RULES or manifest.get('selection')!='all_24_fixed_no_winner_selection'):
        raise ValueError('Protocol changed')
    days=manifest['regular_evaluation_sessions'];_days(days)
    first=datetime.combine(date.fromisoformat(days[0]),time(9,30),NY)
    if (len(days)!=RULES['minimum_regular_sessions'] or stamp(manifest['registered_at'])>=first
            or date.fromisoformat(manifest['development_through'])>=first.date()
            or set(days)&set(manifest['shortened_sessions_report_separately'])):
        raise ValueError('Prospective development/evaluation separation required')
    # A same-named variant from a different pinned strategy revision is not
    # the same experiment. Caller must verify checkout evidence at the run
    # head, not infer it from the current main workflow or file name.
    if (not re.fullmatch('[0-9a-f]{40}',manifest.get('checkout_revision',''))
            or not re.fullmatch('[0-9a-f]{40}',manifest.get('artifact_name_suffix',''))
            or manifest.get('workflow_path')!='.github/workflows/bot2-expanded.yml'):
        raise ValueError('Frozen workflow revision required')
    verified=[];unverified={}
    for item in reports:
        r=item.get('report',item);day=r['session']
        if day not in days:raise ValueError('Unexpected evaluation date')
        evidence=item.get('provenance',{})
        expected_name='bot2-closed-'+day+'-'+manifest['artifact_name_suffix']
        if (r.get('status')!='closed' or evidence.get('checkout_revision')!=manifest['checkout_revision']
                or evidence.get('workflow_path')!=manifest['workflow_path'] or evidence.get('head_branch')!='main'
                or evidence.get('artifact_name')!=expected_name or
                not re.fullmatch('[0-9a-f]{40}',evidence.get('head_sha',''))
                or any(type(evidence.get(k)) is not int or evidence[k]<=0 for k in ('run_id','artifact_id'))):
            unverified[day]='partial, missing or mismatched pinned-run provenance'
            continue
        verified.append(r)
    out=expanded_review(verified,days,prospective=True)
    out['unverified_provenance']={d:v for d,v in unverified.items() if d not in out['closed_sessions']}
    out['registered_revision']=manifest['checkout_revision']
    return out


def bridge_joint_review(reports,expected,minutes_before_close=20):
    checked=bridge.review(reports,expected,minutes_before_close=minutes_before_close)
    rows={}
    for r in reports:
        if r['session'] not in checked['sessions'] or r.get('status')!='closed' or not r.get('bridge',{}).get('through'):
            continue
        if stamp(r['through'])+timedelta(minutes=1)-stamp(r['bridge']['through'])==timedelta(minutes=minutes_before_close):
            rows[r['session']]=r['bridge']
    def trades(key,days):
        f,w,m=key.split('/')
        return [(d,*v) for d in days for v in rows[d]['feeds'][f][w]['models'][m]['trades']]
    out={}
    for key,summary in checked['variants'].items():
        completed=trades(key,summary['days'])
        out[key]=dict(completed=summary['count'],unknown=summary['unknown'],no_fill=summary['no_fill'],
                      net_cents=summary['grid'],missing_sessions=summary['missing_sessions'],
                      joint=joint(completed) if summary['days'] else None)
    comparisons={}
    for f in bridge.FEEDS:
        for m in bridge.MODELS:
            a=f+'/'+bridge.WATCHES[0]+'/'+m;b=f+'/'+bridge.WATCHES[1]+'/'+m
            days=sorted(set(checked['variants'][a]['days'])&set(checked['variants'][b]['days']))
            delta=signed(trades(b,days),trades(a,days))
            comparisons[f+'/'+m]=dict(matched_sessions=days,missing_sessions=sorted(set(expected)-set(days)),
                incremental_cents={str(c):sum(n-c*q for _,_,n,q in delta) for c in COSTS} if days else None,
                incremental_joint=joint(delta) if days else None)
    return dict(family='bridge_only',partial=checked['bridge_is_partial'],sessions=checked['sessions'],
                minutes_before_close=minutes_before_close,variants=out,quality_vs_original=comparisons,
                caveat='Separate descriptive bridge windows; no family inference, selection or full-session claim.')


def shortened_review(reports,frozen):
    """Report one verified shortened-session snapshot only, without changing holdout.

    The caller must retrieve the correct published frozen snapshot and report
    provenance. No calendar inference from a report's declared close. Separate
    the full bridge cutoff from the 20-minute-short bridge cutoff and from core.
    """
    from bot2_data_cohort import validate
    validate(frozen)
    w=frozen['window'];day=w['date'];opened=stamp(w['open']).astimezone(NY);closed=stamp(w['close']).astimezone(NY)
    duration=closed-opened
    if (opened.date().isoformat()!=day or closed.date()!=opened.date() or opened.time()!=time(9,30)
        or not timedelta(minutes=120)<=duration<timedelta(minutes=390)
        or duration%timedelta(minutes=5)):
        raise ValueError('Expected verified shortened market session')
    reports=list(reports)
    for r in reports:
        t=stamp(r['through'])
        if r['session']!=day or not opened<=t<closed:
            raise ValueError('Report outside the shortened frozen window')
        if r.get('frozen_at')!=frozen['frozen_at'] or r.get('prior')!=frozen['prior']:
            raise ValueError('Shortened report does not match the original frozen selection')
    core=_expanded_review(reports,[day],shortened_bounds=(opened,closed))
    return dict(session=day,opened=opened.isoformat(),closed=closed.isoformat(),
                minutes=int(duration/timedelta(minutes=1)),
                core=core,bridge_full=bridge_joint_review(reports,[day],minutes_before_close=1),
                bridge_truncated=bridge_joint_review(reports,[day],minutes_before_close=20),
                regular_holdout_eligible=False,regular_prior_history_eligible=False,
                caveat='Shortened-session descriptive outcomes only; no regular-session pooling, selection or inference. Bridge and expanded core never pooled.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--manifest',type=Path);mode.add_argument('--historical-expected',nargs='+')
    mode.add_argument('--shortened-frozen',type=Path)
    p.add_argument('--bridge',action='store_true')
    p.add_argument('--reports',type=Path,nargs='*',default=[])
    a=p.parse_args()
    reports=[json.loads(f.read_text()) for f in a.reports]
    if a.manifest:
        if a.bridge:p.error('Bridge is not a prospective expanded family')
        result=prospective_review(reports,json.loads(a.manifest.read_text()))
    elif a.shortened_frozen:
        if a.bridge:p.error('Shortened review already separates both bridge windows')
        result=shortened_review(reports,json.loads(a.shortened_frozen.read_text()))
    else:
        result=(bridge_joint_review(reports,a.historical_expected) if a.bridge
                else expanded_review(reports,a.historical_expected))
    print(json.dumps(result,indent=2,allow_nan=False))
