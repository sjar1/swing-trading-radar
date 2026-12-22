"""Aggregate-only cross-session paired confidence comparison.

Publish compact simulated symbol totals, not trade records or prices.
Never combine partial/unavailable sessions or different feeds. Preserve
zero-trade closed sessions as observations, not evidence of positive return.
"""
from collections import Counter
from datetime import date
from bot2_expanded_close import VARIANTS,COSTS


def public(result):
    out={k:v for k,v in result.items() if k!='paired_ledgers'}
    if result['status']!='closed':return out
    aggregate={}
    for label,books in result['paired_ledgers'].items():
        if set(books)!=VARIANTS:raise ValueError('Missing variants')
        aggregate[label]={}
        for variant,b in books.items():
            grouped={}
            for symbol,net,qty in b['trades']:
                g=grouped.setdefault(symbol,{'count':0,'net_cents':0,'shares':0})
                g['count']+=1;g['net_cents']+=net;g['shares']+=qty
            aggregate[label][variant]=grouped
    out['symbol_totals']=aggregate
    return out


def summarize(reports,expected):
    if not expected or len(set(expected))!=len(expected):raise ValueError('Explicit unique holdout dates required')
    for d in expected:date.fromisoformat(d)
    paired={};unavailable={}
    for r in reports:
        day=r['session']
        if day not in expected or r['feed']!='iex':raise ValueError('Unexpected session/feed')
        if r['status']!='closed':
            unavailable[day]=r.get('reason','partial or unavailable');continue
        if 'symbol_totals' not in r:
            unavailable[day]='symbol aggregates not retained';continue
        if day in paired and paired[day]!=r:raise ValueError('Conflicting closed reports')
        if set(r['variants'])!=VARIANTS or set(r['symbol_totals'])!={'baseline','trial'}:
            raise ValueError('Inconsistent matrix')
        for label,books in r['symbol_totals'].items():
            if set(books)!=VARIANTS:raise ValueError('Missing variants')
            for variant,group in books.items():
                stats=r['variants'][variant]['reference' if label=='baseline' else 'trial']
                if any(type(stats[k]) is not int or stats[k]<0 for k in ('completed','unknown','no_fill')):
                    raise ValueError('Invalid outcome denominators')
                counts=Counter()
                for symbol,g in group.items():
                    if not symbol or set(g)!={'count','net_cents','shares'} or any(type(v) is not int for v in g.values()) or not 0<g['count']<=g['shares']:
                        raise ValueError('Invalid symbol totals')
                    counts.update(g)
                grid={str(c):counts['net_cents']-c*counts['shares'] for c in COSTS}
                if stats['completed']!=counts['count'] or stats['grid']!=grid:
                    raise ValueError('Symbol totals do not reconcile')
        paired[day]=r
    if not paired:return dict(matched_sessions=[],missing_sessions=sorted(set(expected)),unavailable=unavailable,variants=None)
    out={}
    for variant in sorted(VARIANTS):
        arms={};concentrations={}
        for label in ('baseline','trial'):
            net=Counter();days=Counter();grid=Counter();completed=unknown=no_fill=0
            for day,r in paired.items():
                s=r['variants'][variant]['reference' if label=='baseline' else 'trial']
                completed+=s['completed'];unknown+=s['unknown'];no_fill+=s['no_fill'];grid.update(s['grid'])
                if s['completed']:days[day]+=s['grid']['2']
                for symbol,g in r['symbol_totals'][label][variant].items():
                    net[symbol]+=g['net_cents']-2*g['shares']
            concentrations[label]=(net,days)
            def exbest(values):
                best=max(sorted(values),key=values.get,default=None)
                return dict(best=best,without_best=sum(values.values())-values[best] if best is not None else None)
            arms[label]=dict(completed=completed,unknown=unknown,no_fill=no_fill,
                grid={str(c):grid[str(c)] for c in COSTS},best_symbol=exbest(net),best_day=exbest(days),
                net_per_trade=grid['0']/completed if completed else None,
                stress_per_trade=grid['2']/completed if completed else None)
        ds,dd=(Counter({k:concentrations['trial'][i][k]-concentrations['baseline'][i][k]
            for k in concentrations['trial'][i].keys()|concentrations['baseline'][i].keys()}) for i in (0,1))
        out[variant]=dict(**arms,incremental={str(c):arms['trial']['grid'][str(c)]-arms['baseline']['grid'][str(c)] for c in COSTS},
                          incremental_symbol=exbest(ds),incremental_day=exbest(dd))
    return dict(matched_sessions=sorted(paired),missing_sessions=sorted(set(expected)-set(paired)),
                unavailable={d:v for d,v in unavailable.items() if d not in paired},variants=out,
                interpretation='Matched closed shadow simulations, no promotion; zero-trade results are not profitability')


def from_capture(report):
    if report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0 or report['raw_retention']!='temporary_runner_only':
        raise ValueError('Expected zero-order data-only artifact')
    day=report['session']
    if report['status']!='closed':
        return dict(session=day,feed='iex',status='unavailable',reason='partial or waiting')
    core=report.get('feeds',{}).get('iex',{}).get('quality',{}).get('confidence_core_matrix',{})
    if core.get('status')!='ok':
        return dict(session=day,feed='iex',status='unavailable',reason=core.get('reason','no matrix'))
    data=core['data']
    if data['session']!=day or data['feed']!='iex' or (data['status']=='closed' and data['through']!=report['through']):
        raise ValueError('Inconsistent matrix identity')
    return data


if __name__=='__main__':
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected',nargs='+',required=True)
    p.add_argument('--reports',nargs='+',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(summarize([from_capture(json.loads(f.read_text())) for f in a.reports],a.expected),indent=2))
