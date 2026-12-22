"""Legacy-only read-only replay. Reduce size after a prior observed stressed loss.

This tests a risk policy on already-qualified archival signals. It neither
reconstructs expanded-engine inputs nor changes any order or risk setting.
"""
import json
import sys
from collections import Counter
from math import floor
import bot2_spread_study as study
import bot2_expansion as x
import bot2_rotation as rotation

POLICIES = ((0,1.0),(1,.5),(3,.5),(1,0.0),(3,0.0))


def replay(days,policy,initial=None):
    lookback,fraction=policy
    prior=list(initial or [])
    trades=[]
    counts=Counter()
    for date,day in sorted(days.items()):
        if prior and prior[-1][0]>=date:
            raise ValueError('Overlapping history')
        losing=set().union(*(symbols for _,symbols in prior[-lookback:])) if lookback else set()
        pool={}
        for group in ('rows','trials'):
            pool[group]=[]
            for row in day[group]:
                if row['signal']!='qualified' or not x.execution_ok(
                        row['bid'],row['ask'],row['entry'],row['stop'],row['cost']):
                    continue
                if row['symbol'] not in losing:
                    pool[group].append(row)
                    continue
                qty=floor(row['qty']*fraction)
                if not qty:
                    counts['cooldown_skip']+=1
                    continue
                c=dict(row,qty=qty)
                if 'net' in row:
                    c['net']=round(row['net']*qty/row['qty'],2)
                pool[group].append(c)
                counts['cooldown_reduced']+=1
        missing=[]
        ledger=study.f.portfolio(pool,study.f.PATTERNS,unresolved=missing)
        counts.update(ledger['counts'])
        pnl=Counter()
        for c in ledger['closed']:
            n=round(c['net']*100)
            trades.append((date,c['symbol'],n,c['qty']))
            pnl[c['symbol']]+=n-2*c['qty']
        # Missing outcomes cannot be interpreted as a favorable session.
        adverse={s for s,n in pnl.items() if n<0}|{c['symbol'] for c in missing}
        prior.append((date,adverse))
    stats=x.summary(trades)
    stats.update(rotation.daily_risk(trades))
    stats.update(completed=len(trades),counts=counts,
                 net_per_trade=stats['net']/len(trades) if trades else None,
                 stress_per_trade=stats['stress']/len(trades) if trades else None)
    return stats,trades,prior


def compare(days):
    earlier={d:v for d,v in days.items() if d<=study.CUT}
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    recent={d:v for d,v in days.items() if d>'2026-12-16'}
    if len(earlier)!=170 or len(later)!=62:
        raise ValueError('Expected original archived split')
    results=[]
    for policy in POLICIES:
        a,t,state=replay(earlier,policy)
        if policy==POLICIES[0]:
            base=a
        results.append(dict(policy=policy,earlier=a,qualifies=(
            a['completed']>=base['completed'] and a['stress']>base['stress'] and
            a['net']>base['net'] and a['stress']>0 and a['without_day']>0 and a['without_symbol']>0)))
    # Diagnostic if none qualify. Earlier results alone choose the setting.
    chosen=max(results[1:], key=lambda v:(v['qualifies'],v['earlier']['stress']))
    for item in (results[0],chosen):
        _,_,state=replay(earlier,item['policy'])
        item['later'],t,state=replay(later,item['policy'],state)
        item['recent'],_,_=replay(recent,item['policy'],state)
        if item is results[0]:
            baseline=t
        else:
            item['incremental']=study.metrics(t+[(d,s,-n,-q) for d,s,n,q in baseline])
    return dict(earlier=results,chosen=chosen['policy'])


if __name__=='__main__':
    print(json.dumps(compare(study.read_days(sys.argv[1:])),allow_nan=False))
