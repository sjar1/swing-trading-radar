"""Research only. python bot2_subset_review.py historical.zip december.zip
All monetary values are cents. Always retain baseline, vary recorded trial labels.
"""
from collections import Counter
import json
import sys
import bot2_spread_study as study

LABELS=study.f.ALTERNATIVES


def replay(days,labels):
    trades=[]
    unresolved=Counter()
    reserve=0
    for day,data in days.items():
        missing=[]
        book=study.f.portfolio(data,labels,unresolved=missing)
        assert len(missing)==book['counts'].get('unknown',0)
        for c in missing:
            unresolved[c['outcome']]+=1
            reserve+=(round(100*c['entry'])-round(100*c['stop'])+round(100*c['cost'])+2)*c['qty']
        trades.extend((day,c['symbol'],round(c['net']*100),c['qty']) for c in book['closed'])
    m=study.metrics(trades)
    grid={i:sum(n-i*q for _,_,n,q in trades) for i in (0,1,2,3,5)}
    return dict(labels=labels,completed=len(trades),missing=unresolved,grid=grid,
                missing_stop_scenario=m['stress']-reserve,**m),trades


def select(prior):
    if len(prior)!=170 or max(prior)!=study.CUT:
        raise ValueError('Expected original 170 prior sessions')
    ranked=[]
    for mask in range(1<<len(LABELS)):
        labels=[s for i,s in enumerate(LABELS) if mask>>i&1]
        m,_=replay(prior,labels)
        if m['completed']>=30:
            m['score']=min(m['stress'],m['without_day'],m['without_symbol'],m['missing_stop_scenario'])
            ranked.append(m)
    return sorted(ranked,key=lambda m:(-m['score'],len(m['labels']),m['labels']))


def report(days):
    ranked=select({k:v for k,v in days.items() if k<=study.CUT})
    later={k:v for k,v in days.items() if '2026-09-17'<=k<='2026-12-16'}
    if len(later)!=62:
        raise ValueError('Incomplete evaluation')
    baseline,ref=replay(later,[])
    chosen,trades=replay(later,ranked[0]['labels'])
    delta=study.metrics(trades+[(d,s,-n,-q) for d,s,n,q in ref])
    return dict(prior=ranked,passing=sum(m['score']>0 for m in ranked),
                baseline=baseline,diagnostic=chosen,delta=delta)


if __name__=='__main__':
    print(json.dumps(report(study.read_days(sys.argv[1:]))))
