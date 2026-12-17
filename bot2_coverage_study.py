"""Offline audit of data availability and entry quality on previously studied sessions."""
import sys
from bot2_sensitivity import load, f
from collections import Counter

def evaluate(days,rule):
    closed=[]
    unknown=0
    for day in days:
        pool=[c for c in day['rows']+day['trials'] if c['signal']=='qualified'
              and c.get('trial') in (None,*f.PATTERNS) and rule(c)]
        ledger=f.portfolio(dict(rows=pool))
        closed.extend(ledger['closed'])
        unknown+=ledger['counts'].get('unknown',0)
    byname=Counter()
    bydate=Counter()
    for c in closed:
        value=round(c['net']*100)
        byname[c['symbol']]+=value
        bydate[c['decision'][:10]]+=value
    net=sum(byname.values())
    return len(closed),unknown,net,net-2*sum(c['qty'] for c in closed),net-max(byname.values(),default=0),net-max(bydate.values(),default=0)

def filters(c):
    x=c.get('context_test')
    leader=c['market']['relative']>=.01
    return {'all':True,'complete':bool(x),'incomplete':not x,
            'complete_leader':bool(x and leader),
            'complete_leader_low_cost':bool(x and leader and c['cost']<=.15*(c['entry']-c['stop'])+1e-9),
            'recovering_leader':bool(x and leader and x['move']<=0),
            'recovering_quiet':bool(x and leader and x['move']<=0 and x['volume_ratio']<=1),
            'recovering_active':bool(x and leader and x['move']<=0 and x['volume_ratio']>1),
            'moderate_move':bool(x and leader and 0<x['move']<=x['noise']),
            'extended_move':bool(x and leader and x['V']),
            'leader_quiet_open':bool(x and leader and x['volume_ratio']<=1),
            'leader_active_open':bool(x and leader and x['volume_ratio']>1)}

if __name__=='__main__':
    hist=load(sys.argv[1])[14:]
    dec=load(sys.argv[2])
    assert len(hist)==206 and len(dec)==12
    for k in filters(dict(market=dict(relative=0))):
        print(k,*[evaluate(days,lambda c:filters(c)[k]) for days in (hist,hist[:156],hist[156:],dec)])
