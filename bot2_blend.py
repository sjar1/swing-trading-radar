"""Offline Bot 2 joint portfolios, amounts in cents. No network or broker calls."""
from collections import Counter
import json,sys
import bot2_reversal as rev

f=rev.f
r=rev.r
MODES=('reference','recovery','momentum','blend','first','breadth')


def combine(day,cohort,mode,exclude=None):
    if mode not in MODES:
        raise ValueError('Unknown comparison')
    base=f.select(day,cohort,'reference')
    leaders=f.select(day,cohort,'leaders')
    def ids(book):
        return {id(c) for rows in book.values() for c in rows}
    original=ids(base)
    trend=ids(leaders)
    pool=[]
    for key in ('rows','trials'):
        for c in day[key]:
            if c['symbol']==exclude or (key=='trials' and c.get('trial') not in r.s.f.PATTERNS):
                continue
            if not f.eligible(c):
                continue
            if id(c) in original:
                label='reference'
            else:
                recovery=rev.phase(c)=='partial'
                momentum=id(c) in trend
                if mode=='breadth':
                    recovery &= c['market']['breadth']<.6
                    momentum &= c['market']['breadth']>=.6
                if recovery and mode not in ('reference','momentum'):
                    label='recovery'
                elif momentum and mode not in ('reference','recovery'):
                    label='momentum'
                else:
                    continue
            pool.append((key,c,label))
    out=dict(rows=[],trials=[])
    seen=set()
    attempts=set()
    for key,c,label in sorted(pool,key=lambda p:(p[1]['decision'],p[2]!='reference',p[0],p[1]['symbol'])):
        identity=(c['decision'],c['symbol'])
        if identity in seen or (mode=='first' and c['symbol'] in attempts):
            continue
        seen.add(identity)
        attempts.add(c['symbol'])
        row=rev.j.manage(c,'stall') if label=='recovery' else c
        out[key].append(dict(row,source=label))
    return out


def replay(days,cohort,mode,exclude=None,omit=None):
    trades=[]
    counts=Counter()
    missing=Counter()
    sources=Counter()
    tickers=Counter()
    peak=slots=0
    reserve=0
    for d,day in sorted(days.items()):
        if d==omit:
            continue
        pending=[]
        ledger=r.s.f.portfolio(combine(day,cohort,mode,exclude),r.s.f.PATTERNS,unresolved=pending)
        counts.update(ledger['counts'])
        missing.update(ledger['unpriced'])
        peak=max(peak,ledger['peak'])
        slots=max(slots,ledger['slots'])
        for c in pending:
            reserve+=(round(100*(c['entry']-c['stop']))+round(100*c['cost'])+2)*c['qty']
        for c in ledger['closed']:
            n,q=round(100*c['net']),c['qty']
            trades.append((d,c['symbol'],n,q))
            sources[c['source']]+=n-2*q
            tickers[c['symbol']]+=n-2*q
    stats=r.s.metrics(trades)
    stats.update(r.daily_risk(trades))
    stats.update(completed=len(trades),missing=missing,counts=counts,by_strategy=sources,
                 by_stock=tickers,peak=peak,slots=slots,stop_scenario=stats['stress']-reserve,
                 grid={i:sum(n-i*q for _,_,n,q in trades) for i in (0,1,2,3,5)})
    for key in ('net','stress'):
        stats[key+'_per_trade']=stats[key]/len(trades) if trades else None
    return stats,trades


def compare(days,cohort):
    output={}
    for mode in MODES:
        m,t=replay(days,cohort,mode)
        if mode=='reference':
            ref=t
        m['delta']=rev.delta(ref,t)
        m['omit']={}
        for key,param in [('best_day','omit'),('best_symbol','exclude')]:
            if m[key]:
                a,_=replay(days,cohort,mode,**{param:m[key]})
                b,_=replay(days,cohort,'reference',**{param:m[key]})
                m['omit'][key]=dict(stress=a['stress'],delta=a['stress']-b['stress'])
        output[mode]=m
    # Remove symbols before allocation so freed capacity may be used.
    stocks=sorted(set().union(*(set(v['by_stock']) for v in output.values())))
    for symbol in stocks:
        baseline,_=replay(days,cohort,'reference',exclude=symbol)
        for mode in ('blend','first','breadth','recovery'):
            m,_=replay(days,cohort,mode,exclude=symbol)
            output[mode].setdefault('leave_out',{})[symbol]=dict(
                completed=m['completed'],stress=m['stress'],delta=m['stress']-baseline['stress'])
    _,t=replay(days,cohort,'blend')
    _,u=replay(days,cohort,'first')
    output['first']['versus_blend']=rev.delta(t,u)
    return output


def report(days):
    prior={d:v for d,v in days.items() if d<=r.s.CUT}
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(prior)!=170 or max(prior)!=r.s.CUT or len(later)!=62:
        raise ValueError('Unexpected split')
    cohort=r.qc.freeze(prior)
    return dict(prior=compare(prior,cohort),later=compare(later,cohort),
                recent=compare({d:v for d,v in days.items() if d>'2026-12-16'},cohort))


if __name__=='__main__':
    print(json.dumps(report(r.s.read_days(sys.argv[1:])),allow_nan=False))
