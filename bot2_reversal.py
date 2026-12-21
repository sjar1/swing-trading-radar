"""Bot 2 offline reversal proxy. No account calls. All reported money in cents."""
from collections import Counter
from math import isfinite
from itertools import product
import json,sys
import bot2_joint as j

f=j.f
r=f.r
GRID=tuple(product(('partial','reclaimed','either'),('hold','fixed10','fixed20','bank','stall')))


def phase(row):
    ctx=row.get('context_test')
    if not ctx:
        return 'unavailable'
    current=ctx['move']
    scale=ctx['noise']
    m=row['market']
    rebound=m['relative']+m['returns']['IWM']
    if not all(map(isfinite,(current,scale,rebound))) or scale<=0 or current<=-1:
        return 'unavailable'
    if rebound<=0:
        return 'no_reversal'
    # Same open denominator. Undo the trailing compounded 15-minute return.
    earlier=(1+current)/(1+rebound)-1
    if earlier>-scale:
        return 'no_reversal'
    return 'partial' if current<0 else 'reclaimed'


def prepare(days,cohort):
    base={}
    extras={}
    counts=Counter()
    for date,day in days.items():
        original=base[date]=f.select(day,cohort,'reference')
        extras[date]=[]
        ids={id(c) for group in original.values() for c in group}
        for key in ('rows','trials'):
            for c in day[key]:
                if id(c) in ids or (key=='trials' and c.get('trial') not in r.s.f.PATTERNS):
                    continue
                if not f.eligible(c):
                    continue
                label=phase(c)
                counts[label]+=1
                if label in ('partial','reclaimed'):
                    extras[date].append((key,c,label))
    return base,extras,counts


def evaluate(prepared,choice):
    base,extras,_=prepared
    days={d:{k:list(v) for k,v in book.items()} for d,book in base.items()}
    if choice:
        label,exit_rule=choice
        for d,events in extras.items():
            for key,c,state in events:
                if label in (state,'either'):
                    days[d][key].append(j.manage(c,exit_rule))
    m,t=r.sub.replay(days,r.s.f.PATTERNS)
    del m['labels']
    m.update(r.daily_risk(t))
    for name in ('net','stress'):
        m[name+'_per_trade']=m[name]/len(t) if t else None
    m['choice']=choice
    return m,t


def delta(base,trial):
    return r.s.metrics(trial+[(d,s,-n,-q) for d,s,n,q in base])


def select(prior):
    if len(prior)!=170 or max(prior)!=r.s.CUT:
        raise ValueError('Use the original earlier period only')
    cohort=r.qc.freeze(prior)
    data=prepare(prior,cohort)
    base,t=evaluate(data,None)
    ranked=[]
    for choice in GRID:
        m,u=evaluate(data,choice)
        inc=m['delta']=delta(t,u)
        m['joint']=j.improves(m,base) and m['stress']>base['stress'] and m['net']>base['net']
        m['floor']=min(inc['stress'],inc['without_day'] or 0,inc['without_symbol'] or 0)
        m['pass']=(m['joint'] and m['floor']>0 and m['missing_stop_scenario']>0
                   and min(m['without_symbol'],m['without_day'])>0
                   and m['stressed_close_drawdown']<=base['stressed_close_drawdown'])
        ranked.append(m)
    ranked.sort(key=lambda a:(not a['pass'],not a['joint'],-a['floor'],-a['completed'],a['choice']))
    return cohort,ranked,base,data[2]


def exclusions(days,cohort,choice,trial,inc):
    # Re-run both books before allocation, retaining the already frozen screen.
    results={}
    for kind in ('symbol','day'):
        for name in sorted({m['best_'+kind] for m in (trial,inc)}-{None}):
            subset={d:{k:[c for c in day[k] if kind!='symbol' or c['symbol']!=name]
                       for k in ('rows','trials')} for d,day in days.items()
                    if kind!='day' or d!=name}
            prepared=prepare(subset,cohort)
            a,t=evaluate(prepared,None)
            b,u=evaluate(prepared,choice)
            results[kind+'/'+name]=dict(completed=b['completed'],missing=b['missing'],
                net=b['net'],stress=b['stress'],incremental=b['stress']-a['stress'])
    return results


def compare(days,cohort,choice):
    data=prepare(days,cohort)
    a,t=evaluate(data,None)
    b,u=evaluate(data,choice)
    return dict(sessions=len(days),counts=data[2],reference=a,trial=b,delta=delta(t,u),
                exclusions=exclusions(days,cohort,choice,b,delta(t,u)),
                blocks=f.blocks(days,u+[(d,s,-n,-q) for d,s,n,q in t]))


def report(days):
    cohort,ranked,base,counts=select({d:v for d,v in days.items() if d<=r.s.CUT})
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(later)!=62:
        raise ValueError('Unexpected comparison period')
    choice=ranked[0]['choice']
    tied=[m['choice'] for m in ranked[1:] if all(m[k]==ranked[0][k] for k in
          ('pass','joint','floor','completed'))]
    return dict(earlier=base,ranked=ranked,counts=counts,later=compare(later,cohort,choice),
                tied_sensitivity=[compare(later,cohort,c) for c in tied],
                recent=compare({d:v for d,v in days.items() if d>'2026-12-16'},cohort,choice))


if __name__=='__main__':
    print(json.dumps(report(r.s.read_days(sys.argv[1:])),allow_nan=False))
