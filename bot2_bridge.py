"""Read-only matched IEX/SIP replay over the fixed premarket universe.
Five-minute decisions, minute-level exits, prior quotes and no imputed volume.
"""
from collections import Counter
from datetime import datetime, timedelta
from statistics import mean, median, pstdev
from pathlib import Path
import json
import os
import urllib.request
import bot2_expansion as x

M=x.M
STEP=5*M
P=x.r.PROXIES


def directional(bars, n=14):
    if len(bars)<2*n:
        return None
    pos=neg=tr=0.
    dx=[]
    for i,(a,b) in enumerate(zip(bars,bars[1:]),1):
        up,down=b['h']-a['h'],a['l']-b['l']
        factor=1 if i<=n else (n-1)/n
        pos=pos*factor+(up if up>max(down,0) else 0)
        neg=neg*factor+(down if down>max(up,0) else 0)
        tr=tr*factor+max(b['h'],a['c'])-min(b['l'],a['c'])
        if i>=n:
            dx.append(100*abs(pos-neg)/(pos+neg) if pos+neg else 0)
    adx=mean(dx[:n])
    for v in dx[n:]:
        adx+=(v-adx)/n
    return dict(adx=round(adx,3),plus=100*pos/tr if tr else 0,minus=100*neg/tr if tr else 0)


def compression(bars):
    if len(bars)<41:
        return None
    closes=[b['c'] for b in bars]
    widths=[]
    for end in range(len(closes)-21,len(closes)):
        w=closes[end-20:end]
        widths.append(4*pstdev(w)/mean(w))
    return widths[-1]<=sorted(widths[:-1])[4] and closes[-1]>max(closes[-6:-1])


def sectors():
    url='https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&offset=0&download=true'
    with urllib.request.urlopen(url,timeout=12) as f:
        rows=json.load(f)['data']['rows']
    return {r['symbol']:r['sector'] for r in rows if r.get('sector') not in (None,'','N/A','--','n/a')}


def holding_sectors(text):
    import csv
    rows=csv.reader(text.splitlines())
    for row in rows:
        if 'Ticker' in row and 'Sector' in row:
            i,j=row.index('Ticker'),row.index('Sector')
            return {v[i].strip():v[j].strip() for v in rows if len(v)>max(i,j)
                    and v[i].strip().isalpha() and v[j].strip() not in ('','-','Cash and/or Derivatives')}
    return {}


def dated_holdings(text,session):
    import csv
    for row in csv.reader(text.splitlines()):
        if len(row)>1 and row[0].strip()=='Fund Holdings as of':
            asof=datetime.strptime(row[1].strip(),'%b %d, %Y').date()
            if 1<=(session-asof).days<=7:
                return holding_sectors(text)
            break
    return {}


def industry_map(session):
    try:
        labels=sectors()
        if labels:
            return labels,'nasdaq'
    except Exception:
        pass
    labels={}
    for number,symbol,slug in [('239710','IWM','ishares-russell-2000-etf'),
                               ('239718','IWR','ishares-russell-mid-cap-etf')]:
        try:
            url=(f'https://www.ishares.com/us/products/{number}/{slug}/latest-holdings.csv'
)
            with urllib.request.urlopen(url,timeout=10) as r:
                labels.update(dated_holdings(r.read(4000000).decode('utf-8-sig'),session))
        except Exception:
            continue
    return labels,'ishares' if labels else 'unavailable'


def coarse_exit(c,rows,post,flat,cutoff):
    # Separate conservative scenario. No high credited on the entry block.
    stamp=x.parse(c['decision'])
    if not post:
        return dict(outcome='missing_update')
    if not c['stop']<post['ap']<=c['entry']:
        return dict(outcome='ask_outside_limit')
    t=stamp
    while t+STEP<=cutoff+M:
        b=rows.get(t)
        if not b:
            return dict(outcome='missing_bar')
        if t==stamp and not c['stop']<b['o']<=c['entry']:
            return dict(outcome='open_outside_limit')
        reason,price=x.r.exit_on_bar(b['o'],b['l'],c['entry'] if t==stamp else b['h'],
                                     c['stop'],c['target'],False,t>=flat)
        if reason:
            return dict(outcome=reason,exit_minute=(t+4*M).isoformat(),
                        net=round((price-c['entry']-c['cost'])*c['qty'],2))
        t+=STEP
    return dict(outcome='pending')


def exit_comparison(events,data,minutes,flat,cutoff):
    counts=Counter()
    attempts=[]
    paired=[]
    for s,t,b,m,v,pattern,q,post in sorted(events,key=lambda e:e[1]):
        c=x.candidate(s,t,b,m,v,pattern,q,True)
        if not c:
            continue
        # Compare only the first admissible entry per stock, even after a no-fill.
        if not any(a['symbol']==s for a in attempts):
            minute=x.simulate(c,minutes[s],post,flat,cutoff,False)
            counts[minute["outcome"]]+=1
            paired.append({**c,**minute})
            attempts.append(dict(c,**coarse_exit(c,data[s],post,flat,cutoff)))
    reference=x.f.portfolio(dict(rows=paired))
    book=x.f.portfolio(dict(rows=attempts))
    trades=[(c['symbol'],round(c['net']*100),c['qty']) for c in book['closed']]
    coarse=Counter(a['outcome'] for a in attempts)
    return dict(signals=len(events),trades=trades,counts=book['counts'],unpriced=book['unpriced'],minute_outcomes=counts,
                coarse_outcomes=coarse,paired_attempts=len(paired),
                matched_minute_counts=reference["counts"],matched_unpriced=reference["unpriced"],
                matched_minute_trades=[(a["symbol"],round(a["net"]*100),a["qty"]) for a in reference["closed"]],
                costs_cents=x.sensitivity(sum(n for _,n,_ in trades),sum(q for _,_,q in trades)))


def five(symbols,start,end,feed):
    data={}
    for i in range(0,len(symbols),100):
        batch=symbols[i:i+100]
        raw=x.paged(batch,'5Min',start,end,feed)
        for s in batch:
            rows={}
            for b in raw[s]:
                t=x.parse(b['t'])
                if t in rows or t<start or t>end or (t-start)%STEP:
                    raise ValueError('Bad five-minute series')
                if x.valid(b) and t+STEP<=end+M:
                    rows[t]=b
            data[s]=rows
    return data


def quality(data,start,prior):
    # The universe is fixed at five minutes. Later bars cannot replace earlier picks.
    ranking={}
    for s,history in prior.items():
        row=data[s].get(start)
        opening=[d[0] for d in history]
        if not row or not all(opening) or len(opening)!=14:
            continue
        rv=row['v']/mean(opening)
        dollars=row['v']*row['c']
        if rv<1 or dollars<100000 or not 10<=row['c']<=150:
            continue
        complete=sum(all(d[j] for d in history) for j in range(68))/68
        score=60*complete+20*min(1,dollars/1000000)+20*min(1,rv/3)
        ranking[s]=round(score,3)
    return dict(sorted(ranking.items(),key=lambda p:(-p[1],p[0]))[:50])


def prior_mid(symbol,at,feed):
    q,_,_=x.r.quote_pair(symbol,at,feed)
    if q and 0<(at-x.parse(q['t'])).total_seconds()<=5 and q['ap']/q['bp']<=1.002:
        return (q['ap']+q['bp'])/2
    return None


def context(data,spy,stamp,feed,cache):
    def change(s):
        b=data[s]
        if stamp-STEP in b and stamp-4*STEP in b:
            return b[stamp-STEP]['c']/b[stamp-4*STEP]['c']-1
    moves={s:change(s) for s in P}
    fallback=[]
    for s in P:
        if moves[s] is not None:
            continue
        vals=[]
        for at in (stamp-3*STEP,stamp):
            if (s,at) not in cache:
                cache[s,at]=prior_mid(s,at,feed)
            vals.append(cache[s,at])
        if not all(vals):
            return None
        moves[s]=vals[1]/vals[0]-1
        fallback.append(s)
    ticks=[spy.get(stamp-i*M) for i in range(16,0,-1)]
    if not all(ticks):
        return None
    vol=sum((b['c']/a['c']-1)**2 for a,b in zip(ticks,ticks[1:]))**.5
    peers={s:change(s) for s in data if s not in P}
    peers={s:v for s,v in peers.items() if v is not None}
    return dict(returns=moves,advancing=sum(v>0 for v in moves.values()),
                volatility=vol,as_of=(stamp-M).isoformat(),quote_proxies=fallback),peers


def quote_window(symbol,stamp,feed):
    """One historical request. Preserve the first update in the reference arm."""
    from urllib.parse import urlencode
    from urllib.error import HTTPError
    if feed not in ('iex','sip') or not symbol.isalpha():
        raise ValueError('Unexpected market data query')
    params=dict(start=(stamp-timedelta(seconds=5)).isoformat(),
                end=(stamp+timedelta(seconds=2)).isoformat(),feed=feed,limit=10000,sort='asc')
    try:
        payload=x.r.historical_get('/v2/stocks/'+symbol+'/quotes?'+urlencode(params))
    except HTTPError as exc:
        if exc.code==403:
            return None,None,'historical_quotes_denied',None
        raise
    if payload.get('next_page_token'):
        return None,None,'truncated',None
    return split_window(payload.get('quotes') or [],stamp)


def split_window(rows,stamp):
    times=[x.parse(q['t']) for q in rows]
    if times!=sorted(times):
        return None,None,'unordered',None
    pre,post,status=x.r.split_quotes(rows,stamp)
    if not pre or post:
        return pre,post,status,post
    later=[q for q,t in zip(rows,times) if stamp<t<=stamp+timedelta(seconds=2)]
    for candidate in later[1:]:
        _,valid,_=x.r.split_quotes([pre,candidate],stamp)
        if valid:
            return pre,None,'later_valid_update',valid
    return pre,None,'invalid_updates' if later else 'no_update',None


def evaluate(data,minutes,prior,watch,sector,start,cutoff,end,flat,feed):
    groups={k:[] for k in ('native','first_valid_update','adx','compression','sector','complete_minutes','quote_free')}
    counts=Counter()
    cache={}
    for n in range(5,1+int((cutoff+M-start)/STEP)):
        stamp=start+n*STEP
        if stamp>=end or stamp>cutoff:
            break
        ctx=context(data,minutes['SPY'],stamp,feed,cache)
        if not ctx:
            counts['missing_context_blocks']+=1
            continue
        base,peers=ctx
        if base['quote_proxies']:
            counts['quote_context_blocks']+=1
        for s in watch:
            bars=[data[s].get(start+i*STEP) for i in range(n)]
            if not all(bars):
                counts['missing_bars']+=1
                continue
            sample=[d[n-1] for d in prior[s]]
            if not all(sample):
                counts['missing_prior']+=1
                continue
            rv=bars[-1]['v']/mean(sample)
            if rv<1.25 or not 10<=bars[-1]['c']<=150:
                counts['volume_or_price']+=1
                continue
            others=[v for name,v in peers.items() if name!=s]
            if len(others)<.75*(len(data)-len(P)-1):
                counts['breadth_coverage']+=1
                continue
            market=dict(base,breadth=sum(v>0 for v in others)/len(others),
                        peers=len(others),relative=peers[s]-base['returns']['IWM'])
            # Use up to 15 preceding native bars, retain full session VWAP.
            pattern=x.setup(bars,market,rv)
            if not pattern:
                counts['market_or_pattern']+=1
                continue
            pre,post,status,alternate=quote_window(s,stamp,feed)
            if not pre:
                counts[status]+=1
                continue
            event=(s,stamp,bars,market,rv,pattern,pre,post)
            groups['native'].append(event)
            groups['first_valid_update'].append((*event[:-1],alternate))
            counts['update_'+status]+=1
            if not base['quote_proxies']:
                groups['quote_free'].append(event)
            prefix=[minutes[s].get(stamp-i*M) for i in range(41,0,-1)]
            if all(prefix[-5:]):
                groups['complete_minutes'].append(event)
            adx=directional(prefix[-28:]) if all(prefix[-28:]) else None
            if adx is None:
                counts['missing_adx']+=1
            elif adx['adx']>=25 and adx['plus']>adx['minus']:
                groups['adx'].append(event)
            if not all(prefix):
                counts['missing_compression']+=1
            elif compression(prefix):
                groups['compression'].append(event)
            peers_in_sector=[v for name,v in peers.items()
                             if name!=s and sector.get(s) and sector.get(name)==sector[s]]
            if len(peers_in_sector)<5:
                counts['missing_sector']+=1
            elif peers[s]>median(peers_in_sector):
                groups['sector'].append(event)
    out={}
    for label,events in groups.items():
        book=x.arm(events,minutes,flat,cutoff,True,False,False)
        trades=[(c['symbol'],round(100*c['net']),c['qty']) for c in book['closed']]
        grid=x.sensitivity(book['net_cents'],sum(q for _,_,q in trades))
        if grid['2']!=book['stress_cents'] or sum(v for _,v,_ in trades)!=grid['0']:
            raise ValueError('Bridge reconciliation')
        out[label]=dict(signals=len(events),trades=trades,costs_cents=grid,
                        filters=book['filters'],counts=book['counts'],unpriced=book['unpriced'])
    out['five_minute_exit']=exit_comparison(groups['native'],data,minutes,flat,cutoff)
    return dict(stages=counts,models=out)


def run(frozen,baseline,now):
    w=frozen['window']
    start,close,end,flat=[x.parse(w[k]) for k in ['open','close','entry_end','flatten_start']]
    if (baseline['mode']!='PAPER_DRY_RUN' or baseline['orders_submitted'] or
            w['date']!=baseline['session'] or frozen['feed']!='iex' or
            x.parse(frozen['frozen_at'])>=start or now.date()!=start.date()):
        raise ValueError('Invalid research inputs')
    cutoff=min(x.parse(baseline['through']),close-M,now.replace(second=0,microsecond=0)-21*M)
    if cutoff<start+25*M:
        return dict(status='waiting_for_delayed_feed')
    names=sorted(frozen['volumes'])+list(P)
    iex=five(names,start,cutoff,'iex')
    watch=quality(iex,start,frozen['volumes'])
    original=list(baseline['watch'])
    pool=sorted(set(watch)|set(original))
    if not pool:
        raise ValueError('No opening candidates')
    sector,source=industry_map(start.date())
    result=dict(status='closed' if cutoff==close-M else 'partial',through=cutoff.isoformat(),
                watch=watch,replacements=len(set(watch)-set(original)),
                sector_provider=source,sector_labels=sum(s in sector for s in pool),feeds={})
    opens=[x.parse(t) for t in frozen['prior']]
    if len(set(opens))!=14 or max(opens)>=start:
        raise ValueError('Invalid history')
    for feed in ('iex','sip'):
        try:
            data=iex if feed=='iex' else five(names,start,cutoff,feed)
            prior=frozen['volumes'] if feed=='iex' else x.history(pool,opens,feed)
            minutes=x.minutes(start,cutoff,feed,pool+['SPY'])
            minutes={s:{k:v for k,v in series.items() if x.valid(v)} for s,series in minutes.items()}
            result['feeds'][feed]={k:evaluate(data,minutes,prior,group,sector,start,cutoff,end,flat,feed)
                                 for k,group in [('original',original),('quality',watch)]}
        except Exception as exc:
            result['feeds'][feed]=dict(error=type(exc).__name__,code=getattr(exc,'code',None))
    return result


if __name__=='__main__':
    if os.environ.get('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Dry run only')
    path,=Path('reports').glob('*.json')
    report=json.loads(path.read_text())
    frozen=json.loads(Path('snapshot/session.json').read_text())
    result=run(frozen,report,datetime.now(x.e.NY))
    report['bridge']=result
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,sort_keys=True,allow_nan=False))
    tmp.replace(path)
    print('### Matched five-minute experiment',result.get('through',result['status']))
    for feed,groups in result.get('feeds',{}).items():
        if 'error' in groups:
            print(feed,'unavailable',groups)
            continue
        for name,g in groups.items():
            b=g['models']['native']
            print('-',feed,name,b['signals'],'signals,',len(b['trades']),'trades, stressed cents',b['costs_cents']['2'])
