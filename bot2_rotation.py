"""Read-only rotation and delayed-entry comparison. Amounts in cents."""
from datetime import datetime,timedelta
from itertools import product
import json,sys
import bot2_subset_review as sub
import bot2_quote_cohort as qc

s=sub.study
RULES=('immediate','retest','lead','lag','lead_else_wait','lag_else_wait')
GRID=tuple(product(RULES,(0,10,20),(False,True)))


def choose(day,rule,cap,eligible):
    if rule not in RULES or cap not in (0,10,20):
        raise ValueError('Unknown simulation')
    result=dict(rows=[],trials=[])
    wait=set()
    def record(key,c):
        if eligible is not None and c['symbol'] not in eligible:
            return
        if cap and 'cap_'+str(cap) in c:
            exit_row=c['cap_'+str(cap)]
            if datetime.fromisoformat(exit_row['exit_minute'])!=datetime.fromisoformat(c['decision'])+timedelta(minutes=cap):
                raise ValueError('Invalid time stop')
            c={**c,**exit_row}
        result[key].append(c)
    for c in day['rows']:
        if c['signal']=='qualified':
            record('rows',c)
    for c in day['trials']:
        if c['signal']!='qualified' or c['trial'] not in s.f.PATTERNS:
            continue
        m=c['market']
        if datetime.fromisoformat(m['as_of'])>=datetime.fromisoformat(c['decision']):
            raise ValueError('Context not prior')
        lead=m['returns']['IWM']>m['returns']['SPY']
        enter=(rule=='immediate' or (rule.startswith('lead') and lead)
               or (rule.startswith('lag') and not lead))
        if enter:
            record('trials',c)
        elif rule=='retest' or rule.endswith('_wait'):
            wait.add((c['symbol'],c['decision']))
    for c in day['trials']:
        if (c.get('trial')=='retest' and c['signal']=='qualified'
                and (c['symbol'],c['origin']) in wait
                and datetime.fromisoformat(c['origin'])<datetime.fromisoformat(c['decision'])):
            record('trials',c)
    return result


def daily_risk(trades):
    totals={}
    for d,_,n,q in trades:
        totals[d]=totals.get(d,0)+n-2*q
    value=peak=drawdown=0
    for d in sorted(totals):
        value+=totals[d]
        peak=max(peak,value)
        drawdown=max(drawdown,peak-value)
    return dict(active_days=len(totals),positive_days=sum(v>0 for v in totals.values()),
                symbols=len({s for _,s,_,_ in trades}),stressed_close_drawdown=drawdown)


def run(days,config,cohort):
    rule,cap,restrict=config
    selected={d:choose(v,rule,cap,cohort if restrict else None) for d,v in days.items()}
    result,trades=sub.replay(selected,sub.LABELS)
    del result['labels']
    result['config']=config
    result.update(daily_risk(trades))
    result['score']=min(result['stress'],result['without_day'] or 0,
                        result['without_symbol'] or 0,result['missing_stop_scenario'])
    return result,trades


def rank(prior):
    if len(prior)!=170 or max(prior)!=s.CUT:
        raise ValueError('Invalid selection period')
    cohort=qc.freeze(prior)
    scores=[run(prior,k,cohort)[0] for k in GRID]
    return cohort,sorted(scores,key=lambda a:(a['completed']<30,-a['score'],a['config']))


def compare(days,config,cohort):
    base,b=run(days,GRID[0],cohort)
    trial,t=run(days,config,cohort)
    return dict(sessions=len(days),base=base,trial=trial,
                delta=s.metrics(t+[(d,k,-n,-q) for d,k,n,q in b]))


def report(days):
    cohort,ranked=rank({k:v for k,v in days.items() if k<=s.CUT})
    later={d:v for d,v in days.items() if '2026-09-17'<=d<='2026-12-16'}
    if len(later)!=62 or ranked[0]['completed']<30:
        raise ValueError('Insufficient sample')
    picked=ranked[0]['config']
    return dict(prior=ranked,passed=sum(r['score']>0 and r['completed']>=30 for r in ranked),
                later=compare(later,picked,cohort),
                recent=compare({k:v for k,v in days.items() if k>'2026-12-16'},picked,cohort))


if __name__=='__main__':
    print(json.dumps(report(s.read_days(sys.argv[1:]))))
