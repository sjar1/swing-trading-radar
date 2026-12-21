"""Offline only. Keep the expanded quote gate fixed across all comparisons."""
import json,sys,random
from collections import Counter
from datetime import datetime
from math import isfinite
import bot2_expansion as x
import bot2_rotation as r

ARMS=('reference','leaders','coverage','both')


def eligible(c):
    if c.get('signal')!='qualified':
        return False
    if not x.execution_ok(c['bid'],c['ask'],c['entry'],c['stop'],c['cost']):
        return False
    market=c['market']
    if datetime.fromisoformat(market['as_of'])>=datetime.fromisoformat(c['decision']):
        raise ValueError('Future context')
    return True


def select(day,cohort,arm):
    if arm not in ARMS:
        raise ValueError('Invalid arm')
    out=dict(rows=[],trials=[])
    for key in out:
        for c in day[key]:
            if (key=='trials' and c.get('trial') not in r.s.f.PATTERNS) or not eligible(c):
                continue
            m=c['market']
            moves=m['returns']
            stock=m['relative']+moves['IWM']
            if any(not isfinite(v) for v in [stock,*moves.values()]):
                raise ValueError('Invalid return')
            lead=stock>max(moves[k] for k in ('IWM','QQQ','SPY','DIA'))
            covered=c['symbol'] in cohort
            original=key=='rows' or moves['IWM']<=moves['SPY']
            if (covered and original or
                    covered and lead and arm in ('leaders','both') or
                    not covered and original and lead and arm in ('coverage','both')):
                out[key].append(c)
    return out


def blocks(dates,delta,draws=10000):
    """Paired moving-block bootstrap. Include every archived no-trade date."""
    dates=sorted(dates)
    if len(dates)<5:
        return None
    pnl=Counter()
    for d,_,n,q in delta:
        if d not in dates:
            raise ValueError('Unpaired date')
        pnl[d]+=n-2*q
    daily=[pnl[d] for d in dates]
    rng=random.Random(21)
    # Circular blocks of five available sessions, truncated to original length.
    n=len(daily)
    doubled=daily+daily
    spans=[sum(doubled[i:i+5]) for i in range(n)]
    values=[]
    for _ in range(draws):
        total=sum(spans[rng.randrange(n)] for _ in range(n//5))
        start=rng.randrange(n)
        values.append(total+sum(doubled[start:start+n%5]))
    values.sort()
    return dict(days=n,positive=sum(v>0 for v in daily),negative=sum(v<0 for v in daily),
                p025=values[draws//40],p975=values[draws-1-draws//40])


def evaluate(days,cohort):
    out={}
    for arm in ARMS:
        filtered={d:select(day,cohort,arm) for d,day in days.items()}
        stats,trades=r.sub.replay(filtered,r.s.f.PATTERNS)
        del stats['labels']
        if arm=='reference':
            ref=[(d,k,-n,-q) for d,k,n,q in trades]
        stats.update(r.daily_risk(trades))
        stats['incremental']=r.s.metrics(trades+ref)
        if arm!='reference':
            stats['paired_stress_blocks']=blocks(days,trades+ref)
        stats['extra_trades']=len(trades)-len(ref)
        out[arm]=stats
    return out


def report(days):
    prior={d:v for d,v in days.items() if d<=r.s.CUT}
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(prior)!=170 or max(prior)!=r.s.CUT or len(later)!=62:
        raise ValueError('Unexpected split')
    cohort=r.qc.freeze(prior)
    return dict(symbols=cohort,prior=evaluate(prior,cohort),later=evaluate(later,cohort),
                recent=evaluate({d:v for d,v in days.items() if d>'2026-12-16'},cohort))


if __name__=='__main__':
    print(json.dumps(report(r.s.read_days(sys.argv[1:]))))
