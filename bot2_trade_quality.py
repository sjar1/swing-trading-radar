"""Offline legacy quote-screen calibration, never an order or expanded backtest.

Fit historical stressed R (net divided by reserved risk), conservatively
charge unknown outcomes to their reserved stop, and shrink toward zero with
10 same-sized zero-return observations. Freeze before evaluating later dates.
Use portfolio reservations unchanged and only prior decision features.
"""
from collections import Counter, defaultdict
from datetime import datetime, time
from math import ceil
from itertools import product
import json
import sys
import bot2_frequency as f
import bot2_rotation as r

s = r.s
GRID = tuple(product(('pattern','clock'),(8,12,20),(0,.1)))
COSTS = (0,1,2,3,5)


def risk(c):
    return (round(100*c['entry'])-round(100*c['stop'])
            +ceil(100*c['cost']-1e-9)+2)*c['qty']


def feature(c, scope):
    label=c.get('trial','baseline')
    if scope=='pattern':
        return (label,)
    if scope!='clock':
        raise ValueError('Unknown quality scope')
    stamp=datetime.fromisoformat(c['decision'])
    clock=stamp.astimezone(s.f.r.NY).time()
    block=0 if clock<time(11) else 1 if clock<time(13) else 2
    return label,block


def pool(day):
    return {k:[c for c in day[k] if f.eligible(c) and
               (k=='rows' or c.get('trial') in s.f.PATTERNS)] for k in ('rows','trials')}


def shadow(days):
    rows=[]
    for date,day in sorted(days.items()):
        missing=[]
        book=s.f.portfolio(pool(day),s.f.PATTERNS,unresolved=missing)
        for c in book['closed']+missing:
            if c['decision'][:10]!=date:
                raise ValueError('Session mismatch')
            reserve=risk(c)
            if reserve<=0:
                raise ValueError('Invalid reserved risk')
            value=(round(c['net']*100)-2*c['qty']) if 'net' in c else -reserve
            rows.append((date,c,value/reserve))
    return rows


def calibrate(history,config):
    scope,minimum,threshold=config
    groups=defaultdict(list)
    for day,c,value in history:
        groups[feature(c,scope)].append((day,c['symbol'],value))
    result={}
    for key,rows in sorted(groups.items()):
        total=sum(v for _,_,v in rows)
        n=len(rows)
        names=Counter(); dates=Counter()
        for d,sym,v in rows:
            names[sym]+=v;dates[d]+=v
        score=total/(n+10)
        # At least 3 distinct symbols and 5 dates; no single best symbol/day
        # suffices to make this calibrated group profitable.
        passed=(n>=minimum and len(names)>=3 and len(dates)>=5 and score>threshold
                and total-max(names.values())>0 and total-max(dates.values())>0)
        result[key]=dict(observations=n,score=score,passed=passed,
                         days=len(dates),symbols=len(names))
    return result


def evaluate(days,config=None,model=None):
    ledgers={}; removed=Counter()
    if config is not None and model is None:
        raise ValueError('Frozen model required')
    for d,day in sorted(days.items()):
        current=pool(day)
        if config is not None:
            for k in current:
                kept=[]
                for c in current[k]:
                    key=feature(c,config[0])
                    if model.get(key,{}).get('passed'):
                        kept.append(c)
                    else:
                        removed['unsupported' if key not in model or
                                model[key]['observations']<config[1] else 'failed_quality']+=1
                current[k]=kept
        ledgers[d]=current
    stats,trades=r.sub.replay(ledgers,s.f.PATTERNS)
    del stats['labels']
    stats.update(r.daily_risk(trades))
    stats['filter_counts']=dict(removed)
    stats['net_per_trade']=stats['net']/len(trades) if trades else None
    stats['stress_per_trade']=stats['stress']/len(trades) if trades else None
    return stats,trades


def passes(row,base):
    return (row['completed']>=base['completed']>0 and
            row['net']>base['net'] and row['stress']>base['stress'] and
            row['stress_per_trade']>base['stress_per_trade'] and
            sum(row['missing'].values())<=sum(base['missing'].values()) and
            row['stressed_close_drawdown']<=base['stressed_close_drawdown'] and
            min(row['without_day'] or 0,row['without_symbol'] or 0,
                row['missing_stop_scenario'])>0)


def paired(days,config,model):
    base,b=evaluate(days)
    trial,t=evaluate(days,config,model)
    delta=t+[(d,s,-n,-q) for d,s,n,q in b]
    return dict(sessions=len(days),base=base,trial=trial,incremental=s.metrics(delta),
                incremental_grid={k:sum(n-k*q for _,_,n,q in delta) for k in COSTS},
                blocks=f.blocks(days,delta),qualified=passes(trial,base))


def report(days):
    dates=sorted(d for d in days if d<=s.CUT)
    later={d:v for d,v in days.items() if s.CUT<d<='2026-12-16'}
    if len(dates)!=170 or dates[-1]!=s.CUT or len(later)!=62:
        raise ValueError('Invalid archive split')
    initial={d:days[d] for d in dates[:85]}
    validation={d:days[d] for d in dates[85:]}
    prior={d:days[d] for d in dates}
    base,_=evaluate(validation)
    hist=shadow(initial)
    scored=[]
    for config in GRID:
        model=calibrate(hist,config)
        result,_=evaluate(validation,config,model)
        scored.append(dict(config=config,result=result,qualified=passes(result,base),
                           supported_groups=sum(v['passed'] for v in model.values())))
    # No-trade outcomes must not be ranked as a successful trading policy.
    choice=max(scored,key=lambda a:(a['qualified'],a['result']['completed']>0,
                                   a['result']['missing_stop_scenario'],
                                   a['result']['completed']))
    config=choice['config']
    frozen=calibrate(shadow(prior),config)
    return dict(fit_through=dates[84],validation_first=dates[85],
                validation_last=dates[-1],selected=config,
                selection_passed=choice['qualified'],validation_base=base,
                choices=scored,frozen=[dict(group=k,**v) for k,v in frozen.items()],
                later=paired(later,config,frozen),
                recent=paired({d:v for d,v in days.items() if d>'2026-12-16'},config,frozen))


if __name__=='__main__':
    print(json.dumps(report(s.read_days(sys.argv[1:])),allow_nan=False))
