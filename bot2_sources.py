"""Post-scan data quality comparisons. No trading decision consumes this module."""
import csv
import json
import os
from datetime import datetime
from pathlib import Path
from urllib.request import urlopen
from statistics import median
import bot2_expansion as x


def optional(fn,*args):
    try:
        return dict(status='ok',data=fn(*args))
    except Exception as exc:
        return dict(status='unavailable',reason=type(exc).__name__,http=getattr(exc,'code',None))


def finra_rows(lines, date, symbols):
    out={}
    for row in csv.DictReader(lines,delimiter='|'):
        if row.get('Symbol') not in symbols or row['Date']!=date:
            continue
        short,total=int(row['ShortVolume']),int(row['TotalVolume'])
        if 0<=short<=total and total>0:
            out[row['Symbol']]=round(short/total,5)
    if not out:
        raise ValueError('No matching FINRA data')
    return dict(date=date,matched=len(out),reported_short_volume_fraction=out)


def finra(day,symbols):
    date=day[:10].replace('-','')
    url='https://cdn.finra.org/equity/regsho/daily/CNMSshvol'+date+'.txt'
    with urlopen(url,timeout=12) as f:
        return finra_rows(f.read(12000000).decode().splitlines(),date,symbols)


def catalog():
    # Public schema only. Never pass a Fintel key to a research report.
    with urlopen('https://api.fintel.io/openapi.json',timeout=10) as response:
        schema=json.load(response)
    return {p:{k:str(v)[:220] for k,v in spec['get'].items()
               if k in ('summary','description') or k.startswith('x-')}
            for p,spec in schema['paths'].items() if 'get' in spec and
            p.endswith(('/intraday-bars','/billing/status','/last-price','/intraday'))}


def archived(rows,now):
    latest={}
    for row in rows:
        if not row.get('price_as_of') or not row.get('retrieved_at_utc'):
            continue
        t=x.parse(row['retrieved_at_utc'])
        price=x.parse(row['price_as_of'])
        if not price<=t<=now:
            continue
        symbol=row['symbol']
        if symbol not in latest or t>x.parse(latest[symbol]['retrieved']):
            latest[symbol]=dict(retrieved=t.isoformat(),as_of=price.isoformat(),
                age_seconds=int((now-price).total_seconds()),short_interest_http=row.get('short_interest_status'))
    return latest


def archive():
    return archived(json.loads(Path('fintel-history.json').read_text()),datetime.now(x.e.NY))


def compare(data,stamp,symbols):
    times=[stamp-i*x.M for i in range(22)]
    usable={s:{t for t,b in data[s].items() if x.valid(b)} for s in data}
    peers=sum({stamp,stamp-15*x.M}<=usable[s] for s in symbols)
    gaps={s:sum(t not in usable[s] for t in (times[:16] if s=='SPY' else [stamp,stamp-15*x.M]))
          for s in x.r.PROXIES}
    return dict(fresh=sum(stamp in usable[s] for s in symbols),
                full5=sum(set(times[:5])<=usable[s] for s in symbols),
                full22=sum(set(times)<=usable[s] for s in symbols),
                peer_pairs=peers,proxy_missing=gaps,
                proxy_complete=not any(gaps.values()))


def paired(frozen,through):
    start=x.parse(frozen['window']['open'])
    # Compare the same completed five-minute boundary using at least 20 minutes delay.
    end=min(x.parse(through),datetime.now(x.e.NY)-21*x.M)
    stamp=start+(int((end+x.M-start)/(5*x.M))*5-1)*x.M
    if stamp<start+21*x.M:
        return dict(waiting=True)
    symbols=set(frozen['volumes'])
    names=sorted(symbols)+list(x.r.PROXIES)
    result=dict(through=stamp.isoformat(),symbols=len(symbols))
    for feed in ('iex','sip'):
        def measure():
            data=x.minutes(stamp-21*x.M,stamp,feed,names)
            return compare(data,stamp,symbols)
        result[feed]=optional(measure)
    return result


def live_quotes(names):
    from urllib.parse import urlencode
    # Never use later quotes to reconstruct a past decision.
    replies={}
    for i in range(0,len(names),100):
        params=urlencode(dict(symbols=','.join(names[i:i+100]),feed='iex'))
        replies.update(x.r.historical_get('/v2/stocks/quotes/latest?'+params)['quotes'])
    now=datetime.now(x.e.NY)
    ages={s:(now-x.parse(q['t'])).total_seconds() for s,q in replies.items()
          if 0<q.get('bp',0)<q.get('ap',0) and q.get('t')}
    return dict(as_of=now.isoformat(),requested=len(names),valid=len(ages),
                within_60s=sum(0<=a<=60 for a in ages.values()),
                within_5s=sum(0<=a<=5 for a in ages.values()),
                benchmark_age_seconds={k:ages.get(k) for k in x.r.PROXIES})


def native(frozen,report,start):
    # Compare exactly the same completed blocks. No forward filling.
    names=sorted(report['watch'])
    end=x.parse(report['through'])
    count=int((end+x.M-start)/(5*x.M))
    if count<5 or not names:
        return dict(waiting=True)
    end=start+count*5*x.M-x.M
    raw=x.paged(names,'5Min',start,end,'iex')
    minutes=x.minutes(start,end,'iex',names)
    out=dict(extra_usable=0,extra_above_125=0,comparable=0,disagree=0,missing_native=0)
    for symbol in names:
        native_rows={x.parse(b['t']):b for b in raw[symbol] if x.valid(b)}
        prior=frozen['volumes'][symbol]
        for j in range(4,min(count,68)):
            sample=[d[j] for d in prior]
            if not all(sample):
                continue
            row=native_rows.get(start+j*5*x.M)
            if not row:
                out['missing_native']+=1
                continue
            rv=x.ratio(minutes[symbol],start,5*(j+1),prior)
            native_rv=row['v']*len(sample)/sum(sample)
            if rv is None:
                out['extra_usable']+=1
                out['extra_above_125']+=int(native_rv>=1.25)
            else:
                out['comparable']+=1
                out['disagree']+=int(abs(rv-native_rv)>1e-8)
    return out


def main():
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Read only')
    path,=Path('reports').glob('*.json')
    report=json.loads(path.read_text())
    frozen=json.loads(Path('snapshot/session.json').read_text())
    if report['mode']!='PAPER_DRY_RUN' or report['orders_submitted'] or report['session']!=frozen['window']['date']:
        raise ValueError('Invalid session')
    sources=dict(native_volume=optional(native,frozen,report,x.parse(frozen['window']['open'])),
                 iex_quotes=optional(live_quotes,sorted(frozen['volumes'])+list(x.r.PROXIES)),
                 paired=optional(paired,frozen,report['through']),
                 finra=optional(finra,frozen['prior'][-1],set(frozen['volumes'])),
                 fintel_archive=optional(archive),fintel_public_schema=optional(catalog))
    report['source_quality']=sources
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(report,sort_keys=True,allow_nan=False))
    tmp.replace(path)
    print('### Independent data checks')
    for k,v in sources.items():
        print('-',k,v['status'])
    d=sources['paired'].get('data',{})
    for feed in ('iex','sip'):
        b=d.get(feed,{}).get('data')
        if b:
            print('-',feed,d['through'],b['full22'],'complete 22-minute histories.',b['peer_pairs'],'peer pairs. Index gaps',b['proxy_missing'])
    print('IEX valid quotes within 60 seconds',sources['iex_quotes'].get('data',{}).get('within_60s','unavailable'))
    print('FINRA matches',sources['finra'].get('data',{}).get('matched','unavailable'))
    print('Fintel archive only. No account credits requested.')


if __name__=='__main__':
    main()
