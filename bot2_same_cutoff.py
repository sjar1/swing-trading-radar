"""Offline same elapsed-window coverage comparison across distinct sessions.

Aggregate receipts do not identify the coverage of individual shared names.
Sharp bounds account for roster churn without imputing missing observations.
No live execution, network access, strategy changes or cross-feed repair.
"""
import argparse
from datetime import date
import json
from pathlib import Path

from bot2_feed_overlap import audit


def common_support(previous, current, previous_names, current_names, periods):
    """Sharp marginal-only bounds on change in coverage of shared names."""
    if type(periods) is not int or periods <= 0:
        raise ValueError('Invalid periods')
    a,b=set(previous_names),set(current_names)
    n=len(a)*periods;m=len(b)*periods;k=len(a&b)*periods
    if any(type(v) is not int or not 0<=v<=cap for v,cap in ((previous,n),(current,m))):
        raise ValueError('Invalid presence margin')
    old=[max(0,previous-(n-k)),min(previous,k)]
    new=[max(0,current-(m-k)),min(current,k)]
    delta=[new[0]-old[1],new[1]-old[0]] if k else None
    return dict(previous_names=len(a),current_names=len(b),shared_names=len(a&b),
                removed_names=len(a-b),added_names=len(b-a),shared_expected=k,
                previous_total=previous,current_total=current,
                previous_shared=old,current_shared=new,shared_delta=delta,
                shared_delta_pp=[100*d/k for d in delta] if k else None,
                direction=('unavailable' if not k else 'increase' if delta[0]>0 else
                           'decrease' if delta[1]<0 else 'unchanged' if delta==[0,0] else 'not_identified'))


def compare(previous, previous_frozen, previous_published,
            current, current_frozen, current_published):
    a=audit(previous,previous_frozen,previous_published)
    b=audit(current,current_frozen,current_published)
    base=dict(previous_session=a['session'],current_session=b['session'],
              previous_status=a['status'],current_status=b['status'])
    if date.fromisoformat(a['session'])>=date.fromisoformat(b['session']):
        raise ValueError('Require distinct chronological sessions')
    if any(r['comparison_status']!='bounded' for r in (a,b)):
        return dict(base,status='unavailable',reason='Both validated matched-feed receipts required')
    if a['minutes']!=b['minutes']:
        return dict(base,status='unavailable',reason='Different elapsed matched windows')
    # A shortened-session morning may be compared descriptively at the
    # same elapsed window, not pooled in the regular-session holdout.
    roster={'universe':(previous_frozen['volumes'],current_frozen['volumes']),
            'cohort':(previous['quality_cohort']['symbols'],current['quality_cohort']['symbols'])}
    result={}
    for metric in a['metrics']:
        periods=a['minutes'] if metric=='minute' else a['minutes']//5
        result[metric]={}
        for label,(old,new) in roster.items():
            result[metric][label]={f:common_support(a['metrics'][metric][label][f],
                 b['metrics'][metric][label][f],old,new,periods) for f in ('iex','sip')}
    benchmarks={s:{f:common_support(a['benchmarks']['individual'][s][f],
                    b['benchmarks']['individual'][s][f],[s],[s],a['minutes'])
                    for f in ('iex','sip')} for s in a['benchmarks']['individual']}
    return dict(base,status='bounded',minutes=a['minutes'],metrics=result,benchmarks=benchmarks,
                caveat='Bounds on coverage changes of common names at equal elapsed cutoffs; not exact symbol-level longitudinal observations or profitability. Shortened day comparisons are descriptive only.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for kind in ('previous','current'):
        p.add_argument(kind,type=Path);p.add_argument(kind+'_frozen',type=Path)
        p.add_argument('--'+kind+'-published',required=True)
    r=p.parse_args();read=lambda x:json.loads(x.read_text())
    print(json.dumps(compare(read(r.previous),read(r.previous_frozen),r.previous_published,
                             read(r.current),read(r.current_frozen),r.current_published),indent=2,allow_nan=False))
