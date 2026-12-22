"""Read-only comparison of recovery matrices from identical closed sessions.

Each matrix is audited separately. Only complete paired session sets may
support an eligibility screen. No selection, trade placement, or deployment.
Money in cents. Use explicit expected session dates, frozen prospectively.
"""
from collections import Counter
from datetime import date
from pathlib import Path
import argparse
import json
import bot2_expanded_close as audit
from bot2_recovery_matrix import POLICIES

ARMS=('reference','repaired_reference',*POLICIES)


def matrices(report):
    arms={k:report.get(k) for k in ARMS[:2]}
    arms.update({k:report.get('experiments',{}).get(k) for k in POLICIES})
    return arms


def coverage(report):
    """Missing reasons are observation counts, not inferred P&L."""
    skips=report.get('skipped',{})
    blocks=report.get('volume_probe',{}).get('blocks')
    watch=len(report.get('watch',[]))
    if blocks is not None:
        assessed=sum(int(b.get('valid',0))+int(b.get('missing_prior_volume',0))+
                    int(b.get('missing_current_volume',0)) for b in blocks.values())
        expected=len(blocks)*watch
        usable=sum(b.get('valid',0) for b in blocks.values())
        if expected!=assessed:
            raise ValueError('Unreconciled reference volume blocks')
    else:
        valid=sum(skips.get(k,0) for k in ('input_minute_agrees','input_native_only'))
        assessed=valid+sum(skips.get(k,0) for k in ('missing_prior','missing_native','volume_conflict','price_conflict','unaligned'))
        expected=report.get('coverage',{}).get('expected_volume_checks')
        if expected is not None and expected!=assessed:
            raise ValueError('Unreconciled recovery volume checks')
        usable=valid
    return dict(screened=report.get('screened'),available=report.get('available'),watch=watch,
                observed_volume_checks=assessed,usable_volume_checks=usable,
                observed_volume_fraction=usable/expected if expected else None,
                events=report.get('events'),skipped=skips,
                raw_coverage=report.get('coverage'))


def comparison(a,b):
    """Matched variant vs original same variant, preserving policy identities."""
    out={}
    for name in sorted(audit.VARIANTS):
        trades_a=[(d,*v) for d,rows in a.items() for v in rows[name]['trades']]
        trades_b=[(d,*v) for d,rows in b.items() for v in rows[name]['trades']]
        def stats(rows,trades):
            grid={str(c):sum(n-q*c for _,_,n,q in trades) for c in audit.COSTS}
            unknown=sum(v[name]['unknown'] for v in rows.values())
            no_fill=sum(v[name]['no_fill'] for v in rows.values())
            win=sum(n-2*q>0 for _,_,n,q in trades)
            return dict(completed=len(trades),unknown=unknown,no_fill=no_fill,grid=grid,
                        stressed_winners=win,stress_per_trade=grid['2']/len(trades) if trades else None,
                        net_per_trade=grid['0']/len(trades) if trades else None,
                        **concentration(trades))
        ref=stats(a,trades_a); trial=stats(b,trades_b)
        delta=trades_b+[(d,s,-n,-q) for d,s,n,q in trades_a]
        out[name]=dict(reference=ref,trial=trial,
                       incremental={str(c):trial['grid'][str(c)]-ref['grid'][str(c)] for c in audit.COSTS},
                       incremental_concentration=concentration(delta))
    return out


def concentration(trades):
    values={0:Counter(),1:Counter()}
    total=0
    for row in trades:
        stressed=row[2]-2*row[3]
        total+=stressed
        for i,c in values.items():
            c[row[i]]+=stressed
    result={}
    for i,label in ((0,'day'),(1,'symbol')):
        best=max(sorted(values[i]),key=values[i].get,default=None)
        result['best_'+label]=best
        result['without_'+label]=total-values[i][best] if best else None
    return result


def review(reports,expected,feed):
    if feed not in ('iex','sip'):
        raise ValueError('Choose one feed')
    if not expected or len(set(expected))!=len(expected):
        raise ValueError('Expected unique session dates')
    for d in expected:
        date.fromisoformat(d)
    expected=set(expected)
    all_arms={k:{} for k in ARMS}
    diagnostics={k:{} for k in ARMS}
    unavailable={k:{} for k in ARMS}
    raw={}
    for envelope in reports:
        arms=matrices(envelope)
        # The original may be unavailable; recovery arms still identify the day.
        usable=[v for v in arms.values() if isinstance(v,dict) and v.get('status')=='closed']
        if not usable:
            raise ValueError('No identifiable closed matrix')
        day=usable[0]['session']; through=usable[0]['through']
        snapshot=usable[0].get('snapshot_id')
        if len(usable)>1 and (not snapshot or any(v.get('snapshot_id')!=snapshot for v in usable)):
            raise ValueError('Matched frozen snapshot required')
        if day not in expected:
            raise ValueError('Unexpected session')
        for key,v in arms.items():
            if v is None or v.get('status')!='closed':
                unavailable[key][day]=(v or {}).get('reason','missing or partial')
                continue
            if (v.get('feed')!=feed or v['session']!=day or
                v['through']!=through or v.get('policy','original')!=(key if key in POLICIES else 'original')):
                raise ValueError('Inconsistent matrix identity or cutoff')
            if (key,day) in raw and raw[key,day]!=v:
                raise ValueError('Conflicting duplicate matrix')
            raw[key,day]=v
            all_arms[key][day]=audit.audit(v)
            diagnostics[key][day]=coverage(v)
    result={}
    for key in ARMS[1:]:
        days=set(all_arms['reference']) & set(all_arms[key])
        for day in days:
            original=raw['reference',day]; trial=raw[key,day]
            if (not original.get('snapshot_id') or trial.get('snapshot_id')!=original['snapshot_id']
                    or trial['through']!=original['through']):
                raise ValueError('Matched frozen snapshot and cutoff required')
        paired=comparison({d:all_arms['reference'][d] for d in sorted(days)},
                          {d:all_arms[key][d] for d in sorted(days)}) if days else None
        result[key]=dict(paired_sessions=sorted(days),missing_sessions=sorted(expected-days),
                         variants=paired)
    return dict(feed=feed,expected=sorted(expected),
                missing={k:sorted(expected-set(v)) for k,v in all_arms.items()},
                unavailable=unavailable,coverage=diagnostics,comparisons=result)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--feed',required=True,choices=('sip','iex'))
    p.add_argument('--expected',required=True,nargs='+')
    p.add_argument('--reports',required=True,nargs='+',type=Path)
    a=p.parse_args()
    print(json.dumps(review([json.loads(v.read_text()) for v in a.reports],a.expected,a.feed),
                     allow_nan=False))
