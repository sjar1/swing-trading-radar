"""Offline profit-per-trade and activity comparison. Money in cents."""
import json,sys
from datetime import datetime,timedelta
from itertools import product
import bot2_frequency as f

r=f.r
GRID=tuple(product((100,125,150),(0,500,750),('hold','stall','bank','fixed10','fixed20'),('all','extra')))


def margin(c,ratio,dollars_cents):
    cost=round(100*c['cost'])+2
    reward=round(100*(c['target']-c['entry']))-cost
    risk=round(100*(c['entry']-c['stop']))+cost
    return risk>0 and 100*reward>=ratio*risk and reward*c['qty']>=dollars_cents


def checkpoint(c,n):
    cutoff=datetime.fromisoformat(c['decision'])+timedelta(minutes=n)
    cap=c.get('cap_'+str(n))
    if cap is None:
        if 'net' in c and datetime.fromisoformat(c['exit_minute'])>=cutoff:
            raise ValueError('Missing checkpoint')
        return None
    if datetime.fromisoformat(cap['exit_minute'])!=cutoff or (
            'exit_minute' in c and datetime.fromisoformat(c['exit_minute'])<cutoff):
        raise ValueError('Inconsistent checkpoint')
    return cap


def manage(c,rule):
    if rule=='hold':
        return c
    if rule in ('fixed10','fixed20'):
        cap=checkpoint(c,int(rule[-2:]))
    elif rule in ('stall','bank'):
        # Observe minute ten. Only a later scheduled exit at minute twenty can change.
        observed=checkpoint(c,10)
        if observed is None:
            return c
        positive=round(100*observed['net'])>2*c['qty']
        if positive!=(rule=='bank'):
            return c
        cap=checkpoint(c,20)
    else:
        raise ValueError('Unknown exit')
    return {**c,**cap} if cap else c


def prepare(days,cohort):
    result={}
    for date,day in days.items():
        base=f.select(day,cohort,'reference')
        wide=f.select(day,cohort,'leaders')
        original={id(c) for rows in base.values() for c in rows}
        result[date]={k:[(c,id(c) in original) for c in v] for k,v in wide.items()}
    return result


def run(data,config):
    days={}
    for date,day in data.items():
        out=days[date]=dict(rows=[],trials=[])
        for key,rows in day.items():
            for c,original in rows:
                if config in ('reference','leaders'):
                    if original or config=='leaders':
                        out[key].append(c)
                else:
                    ratio,floor,exit_rule,scope=config
                    if original and scope=='extra':
                        out[key].append(c)
                    elif margin(c,ratio,floor):
                        out[key].append(manage(c,exit_rule))
    m,trades=r.sub.replay(days,r.s.f.PATTERNS)
    del m['labels']
    m.update(r.daily_risk(trades))
    m['config']=config
    for key in ['net','stress']:
        m[key+'_per_trade']=m[key]/len(trades) if trades else None
    return m,trades


def improves(a,b):
    return (a['completed']>b['completed']>0 and a['active_days']>b['active_days']
            and all(a[k]>b[k] for k in ('net_per_trade','stress_per_trade')))


def rank(prior):
    if len(prior)!=170 or max(prior)!=r.s.CUT:
        raise ValueError('Wrong prior sessions')
    cohort=r.qc.freeze(prior)
    base,ranked=score(prior,cohort)
    return cohort,base,ranked


def score(prior,cohort):
    data=prepare(prior,cohort)
    base,_=run(data,'reference')
    ranked=[]
    for config in GRID:
        m,_=run(data,config)
        m['improved']=improves(m,base)
        m['floor']=min(m['stress'],m['without_day'] or 0,m['without_symbol'] or 0,m['missing_stop_scenario'])
        m['joint_total']=m['improved'] and m['stress']>base['stress'] and m['net']>base['net']
        m['risk_ok']=m['stressed_close_drawdown']<=base['stressed_close_drawdown']
        m['pass']=m['joint_total'] and m['risk_ok'] and m['floor']>0
        ranked.append(m)
    # If none pass, report only a diagnostic with higher activity where possible.
    ranked.sort(key=lambda a:(not a['pass'],not a['improved'],
                not (a['completed']>base['completed'] and a['active_days']>base['active_days']),
                -a['floor'] if a['completed'] else float('inf'),a['config']))
    return base,ranked


def compare(days,cohort,config):
    data=prepare(days,cohort)
    out={}
    for key,arm in [('reference','reference'),('leaders','leaders'),('trial',config)]:
        m,trades=run(data,arm)
        if key=='reference':
            inverse=[(d,s,-n,-q) for d,s,n,q in trades]
        else:
            m['delta']=r.s.metrics(trades+inverse)
            m['blocks']=f.blocks(days,trades+inverse)
            m['improved']=improves(m,out['reference'])
        out[key]=m
    return out


def walk(prior,later,cohort):
    # Keep the coverage cohort fixed. Update only using completed earlier blocks.
    past=dict(prior)
    results=[]
    for key in sorted({d[:7] for d in later}):
        block={d:v for d,v in later.items() if d.startswith(key)}
        if max(past)>=min(block):
            raise ValueError('Overlapping samples')
        _,rules=score(past,cohort)
        best=rules[0]
        results.append(dict(through=max(past),first=min(block),last=max(block),
                            qualified=sum(a['pass'] for a in rules),
                            joint=sum(a['joint_total'] for a in rules),
                            selected=best['config'] if best['pass'] else None))
        past.update(block)
    return results


def report(days):
    cohort,base,ranked=rank({d:v for d,v in days.items() if d<=r.s.CUT})
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(later)!=62:
        raise ValueError('Wrong later sessions')
    choice=ranked[0]['config']
    return dict(base=base,ranked=ranked,walk=walk({d:v for d,v in days.items() if d<=r.s.CUT},later,cohort),later=compare(later,cohort,choice),
                recent=compare({d:v for d,v in days.items() if d>'2026-12-16'},cohort,choice))


if __name__=='__main__':
    print(json.dumps(report(r.s.read_days(sys.argv[1:])),allow_nan=False))
