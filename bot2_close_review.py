"""Summarize independently simulated portfolios. No account actions or training."""
import json
from collections import Counter
from pathlib import Path
from datetime import datetime,timedelta


def eligible(window, now):
    opened=datetime.fromisoformat(window['open'])
    close=datetime.fromisoformat(window['close'])
    return (now.date()==opened.date() and now>=opened+timedelta(minutes=5)
            and not close<=now<close+timedelta(minutes=21))


def metrics(trades,grid,unknown):
    symbols=Counter()
    net=qty=0
    for s,n,q in trades:
        if type(q)!=int or q<=0 or type(n)!=int:
            raise ValueError('Invalid simulation')
        symbols[s]+=n-2*q
        net+=n
        qty+=q
    if grid!={str(i):net-i*qty for i in (0,1,2,3,5)}:
        raise ValueError('Cost mismatch')
    best=max(symbols,key=symbols.get,default=None)
    return dict(completed=len(trades),shares=qty,unknown=unknown,net=net,stress=net-2*qty,
                best_symbol=best,without_best=net-2*qty-symbols[best] if best else None,
                stress5=net-5*qty,break_even_extra_cents=net/qty if qty else None)


def classify(book):
    # Count admitted attempts only. Earlier reports may lack reason codes.
    total=book.get('counts',book.get('portfolio',{})).get('unknown',0)
    reasons=book.get('unpriced',{'unspecified':total} if total else {})
    if (any(type(n)!=int or n<0 for n in reasons.values()) or sum(reasons.values())!=total):
        raise ValueError('Unpriced attempts do not reconcile')
    return dict(unknown=total,unpriced=reasons,pending=reasons.get('pending',0),
                missing=sum(v for k,v in reasons.items() if k.startswith('missing_')))


def review(report):
    if report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0:
        raise ValueError('Expected dry run')
    output={}
    def add(key,b):
        trades=b.get('trades')
        if trades is None:
            trades=[(c['symbol'],round(c['net']*100),c['qty']) for c in b['closed']]
        output[key]=metrics(trades,b.get('cost_grid_cents',b.get('costs_cents',b.get('net'))),
                            classify(b)['unknown'])
        output[key].update(classify(b))
        if 'unknown' in b:
            output[key]['candidate_unknown']=b['unknown']
    for k,b in report['variants'].items():
        add('core/'+k,b)
    for k,b in report['volume_probe']['levels'].items():
        add('volume/'+k,b)
    for k,b in report['timing']['portfolios'].items():
        add('timing/'+k,b)
        for name,variant in report['timing']['screens'][k].items():
            add('timing/'+k+'/'+name,variant)
    for group in ('lead_trial','persistence'):
        for k,b in report[group].items():
            if isinstance(b,dict) and 'closed' in b:
                add(group+'/'+k,b)
    bridge=report.get('bridge',{})
    complete=[]
    exit_checks={}
    for feed,groups in bridge.get('feeds',{}).items():
        if 'error' in groups:
            continue
        for watch in ('original','quality'):
            for k,b in groups[watch]['models'].items():
                name='/'.join((feed,watch,k))
                add(name,b)
                if 'matched_minute_trades' in b:
                    rows=b['matched_minute_trades']
                    grid={str(i):sum(n-i*q for _,n,q in rows) for i in (0,1,2,3,5)}
                    ref=metrics(rows,grid,b['matched_minute_counts'].get('unknown',0))
                    reference=dict(counts=b['matched_minute_counts'])
                    if 'matched_unpriced' in b:
                        reference['unpriced']=b['matched_unpriced']
                    ref.update(classify(reference))
                    output[name+'/minute_reference']=ref
                    if any(sum(b[t].values())!=b['paired_attempts']
                           for t in ('minute_outcomes','coarse_outcomes')):
                        raise ValueError('Exit attempts disagree')
                    exit_checks[name]=dict(attempts=b['paired_attempts'],
                        minute=b['minute_outcomes'],five=b['coarse_outcomes'],
                        net_change=output[name]['net']-ref['net'],
                        stress_change=output[name]['stress']-ref['stress'])
        complete.append(feed)
    paired=(set(complete)=={'iex','sip'} and report['status']==bridge.get('status')=='closed'
            and bridge.get('through')==report['through'])
    return dict(through=report['through'],paired_close=paired,feeds=complete,
                matched_through=bridge.get('through'),portfolios=output,exit_checks=exit_checks)


def render(result):
    print('### Bot 2 research review')
    print('Matched cutoff',result['matched_through'],'· both feeds closed',result['paired_close'])
    print('Each row represents an alternative. Unknowns are excluded from returns. All dollar amounts include modeled costs.')
    print('\n| Test | Trades | Unknown | Net | +2¢ | +5¢ | +2¢ without best symbol |')
    print('|---|---:|---:|---:|---:|---:|---:|')
    for k,b in result['portfolios'].items():
        if k.startswith('core/') and k not in ('core/reference','core/combined'):
            continue
        def fmt(key):
            return f"{b[key]/100:.2f}" if b['completed'] and b[key]!=None else '—'
        print('|',k,'|',b['completed'],'|',b['unknown'],'|',fmt('net'),'|',fmt('stress'),
              '|',fmt('stress5'),'|',fmt('without_best'),'|')


    print('\n### Unresolved portfolio attempts')
    print('Earlier snapshots without reason codes are marked unspecified. Portfolios overlap.')
    for name,book in result['portfolios'].items():
        if book['unpriced']:
            print('-',name,'·',', '.join(f"{key} {n}" for key,n in sorted(book['unpriced'].items())))


if __name__=='__main__':
    path,=Path('reports').glob('*.json')
    report=json.loads(path.read_text())
    result=review(report)
    report['comparison']=result
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,allow_nan=False,sort_keys=True))
    tmp.replace(path)
    render(result)
