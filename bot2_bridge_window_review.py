"""Offline bridge-only attribution across equally truncated session windows.

Do not pool these results with expanded core or legacy. Missing arms, partial
windows and unresolved outcomes remain explicit; no selection or order path.
"""
import argparse
from collections import Counter
from datetime import date, datetime, timedelta
import json
from pathlib import Path
from bot2_close_review import metrics, classify

COSTS=(0,1,2,3,5)
FEEDS=('iex','sip')
WATCHES=('original','quality')
MODELS=('adx','complete_minutes','compression','native','quote_free','sector')


def stamp(value):
    v=datetime.fromisoformat(value)
    if v.utcoffset() is None:raise ValueError('Timezone required')
    return v


def review(reports,expected,*,minutes_before_close):
    if type(minutes_before_close) is not int or minutes_before_close<1 or not expected or len(set(expected))!=len(expected):
        raise ValueError('Explicit unique sessions and cutoff required')
    for day in expected:date.fromisoformat(day)
    sessions={}; excluded={}
    for r in reports:
        day=r['session']
        if day not in expected or r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0 or r.get('feed')!='iex':
            raise ValueError('Unexpected date or non-dry run')
        if r['status']!='closed':
            excluded[day]='outer report partial';continue
        b=r.get('bridge',{})
        if b.get('status') not in ('closed','partial'):
            excluded[day]='bridge unavailable';continue
        ct=stamp(b['through']);outer=stamp(r['through'])
        if ct.date().isoformat()!=day or outer.date().isoformat()!=day:
            raise ValueError('Cutoff session mismatch')
        if outer+timedelta(minutes=1)-ct!=timedelta(minutes=minutes_before_close):
            excluded[day]='different bridge cutoff';continue
        if (b['status']=='closed')!=(ct==outer):
            raise ValueError('Bridge status inconsistent')
        if day in sessions and sessions[day]!=b:
            raise ValueError('Conflicting duplicate bridge')
        sessions[day]=b
    result={}
    for f in FEEDS:
        for w in WATCHES:
            for model in MODELS:
                by_symbol=Counter();by_day=Counter();grid=Counter();unknown=no_fill=count=signals=0
                included=[];missing=[]
                for day in sorted(expected):
                    r=sessions.get(day,{}).get('feeds',{}).get(f,{}).get(w,{}).get('models',{}).get(model)
                    if r is None:missing.append(day);continue
                    trades=r['trades'];q=classify(r);m=metrics(trades,r['costs_cents'],q['unknown'])
                    for k in ('signals',):
                        if type(r[k]) is not int or r[k]<0:raise ValueError('Invalid signals')
                    nf=r.get('counts',{}).get('no_fill',0)
                    if type(nf) is not int or nf<0 or len(trades)+q['unknown']+nf>r['signals']:
                        raise ValueError('Invalid outcome counts')
                    count+=m['completed'];unknown+=m['unknown'];no_fill+=nf;signals+=r['signals']
                    grid.update(r['costs_cents']);included.append(day)
                    if trades:by_day[day]+=m['stress']
                    for s,n,qty in trades:by_symbol[s]+=n-2*qty
                def exbest(vals):
                    key=max(sorted(vals),key=vals.get,default=None)
                    return dict(best=key,without_best=sum(vals.values())-vals[key] if key is not None else None)
                result[f+'/'+w+'/'+model]=dict(days=included,missing_sessions=missing,signals=signals,
                    count=count,unknown=unknown,no_fill=no_fill,grid={str(c):grid[str(c)] for c in COSTS} if included else None,
                    best_symbol=exbest(by_symbol),best_day=exbest(by_day))
    return dict(sessions=sorted(sessions),excluded={d:v for d,v in excluded.items() if d not in sessions},
                minutes_before_close=minutes_before_close,bridge_is_partial=minutes_before_close>1,variants=result,
                caveat='Equal cutoff relative to outer closed report, not full closed sessions unless cutoff matches; overlapping arms not pooled together.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected',required=True,nargs='+')
    p.add_argument('--minutes-before-close',required=True,type=int)
    p.add_argument('--reports',required=True,nargs='+',type=Path)
    a=p.parse_args()
    print(json.dumps(review([json.loads(f.read_text()) for f in a.reports],a.expected,
                           minutes_before_close=a.minutes_before_close),indent=2))
