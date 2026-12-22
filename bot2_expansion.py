"""Isolated read-only Bot 2 research. No submission or learning interface."""
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta
from math import ceil, isfinite
from pathlib import Path
from statistics import mean
import intraday_engine as e
import bot2_forward as f
from intraday_calendar import session_window

r = f.r
M = timedelta(minutes=1)
parse = datetime.fromisoformat


def universe(quotes, assets):
    allowed = {a['symbol'] for a in assets if a.get('tradable') is True
               and a.get('status') == 'active' and a.get('class') == 'us_equity'
               and a.get('exchange') in ('NYSE','NASDAQ','AMEX')}
    ranks = {}
    for q in quotes:
        s = q.get('symbol','')
        cap = q.get('marketCap') or 0
        vol = q.get('averageDailyVolume3Month') or q.get('averageVolume') or 0
        if (s in allowed and re.fullmatch('[A-Z]{1,5}', s)
                and q.get('quoteType') == 'EQUITY' and q.get('currency') == 'USD'
                and 300e6 <= cap < 10e9 and isfinite(vol) and vol > 0):
            ranks[s] = vol
    return sorted(ranks, key=lambda x: (-ranks[x], x))[:500]


def yahoo():
    import yfinance as yf
    Q = yf.EquityQuery
    query = Q('and', [Q('eq',['region','us']),
                      Q('btwn',['intradaymarketcap',300000000,10000000000])])
    quotes = []
    for offset in range(0, 1000, 250):
        page = yf.screen(query, size=250, offset=offset,
                         sortField='avgdailyvol3m', sortAsc=False)['quotes']
        quotes.extend(page)
        if len(page) < 250:
            break
    return quotes


def nasdaq():
    import urllib.request
    url = 'https://api.nasdaq.com/api/screener/stocks?tableonly=true&limit=10000&offset=0&download=true'
    with urllib.request.urlopen(url, timeout=25) as response:
        raw = json.load(response)['data']['rows']
    for row in raw:
        try:
            cap = float(str(row['marketCap']).replace(',',''))
            volume = float(str(row['volume']).replace(',',''))
        except (ValueError,KeyError,TypeError):
            continue
        name = row['name'].lower()
        if not any(k in name for k in ('common stock','ordinary shares','common shares')):
            continue
        if any(k in name for k in ('warrant','preferred','depositary','rights to')):
            continue
        yield dict(symbol=row['symbol'],marketCap=cap,averageVolume=volume,
                   quoteType='EQUITY',currency='USD')


def discover():
    assets = e.api(e.PAPER, '/v2/assets?status=active&asset_class=us_equity')
    for label,source in [('yahoo',yahoo),('nasdaq',nasdaq)]:
        try:
            symbols = universe(source(),assets)
        except Exception as exc:
            print(label,type(exc).__name__,file=__import__('sys').stderr)
            continue
        if len(symbols)>=300:
            return symbols,label
        print(label,len(symbols),'eligible',file=__import__('sys').stderr)
    raise ValueError('No source returned 300 eligible stocks')


def paged(symbols, timeframe, start, end, feed):
    from urllib.parse import urlencode
    params = dict(symbols=','.join(sorted(symbols)),timeframe=timeframe,
                  start=start.isoformat(),end=end.isoformat(),feed=feed,
                  adjustment='raw',limit=10000)
    rows = {s:[] for s in symbols}
    tokens = set()
    while True:
        page = r.historical_get('/v2/stocks/bars?'+urlencode(params))
        for s, values in (page['bars'] or {}).items():
            rows[s].extend(values)
        token = page.get('next_page_token')
        if not token:
            return rows
        if token in tokens or len(tokens)>=50:
            raise ValueError('Invalid pagination')
        tokens.add(token)
        params['page_token'] = token


def minutes(start, end, feed, symbols):
    result = {}
    for i in range(0,len(symbols),20):
        for s, bars in paged(symbols[i:i+20],'1Min',start,end,feed).items():
            rows = {}
            for b in bars:
                stamp = parse(b['t']).astimezone(e.NY)
                if not start<=stamp<=end or stamp in rows or (stamp-start)%M:
                    raise ValueError('Invalid minute bar')
                rows[stamp] = b
            result[s]=rows
    return result


def history(symbols, opens, feed):
    # A full session is 78 five-minute bins. Keep requests below 10,000 bars.
    out = {s:[] for s in symbols}
    for start in opens:
        for i in range(0,len(symbols),100):
            batch = symbols[i:i+100]
            raw = paged(batch,'5Min',start,start+385*M,feed)
            for s in batch:
                bins = {}
                for bar in raw.get(s,[]):
                    t = parse(bar['t'])
                    if t in bins or not start <= t <= start+385*M or (t-start) % (5*M):
                        raise ValueError('Bad historical bar')
                    bins[t] = bar['v']
                out[s].append([bins.get(start+i*5*M) for i in range(78)])
    return out


def prepare(now, path, feed):
    calendar = e.api(e.PAPER, '/v2/calendar?start='+str(now.date()-timedelta(days=40))
                     +'&end='+str(now.date()))
    today = session_window(calendar[-1], now)
    start = parse(today['open'])
    if now >= start:
        raise ValueError('Freeze the cohort before open')
    opens = sorted({parse(d['date']+'T09:30').replace(tzinfo=e.NY) for d in calendar
                    if d['open']=='09:30' and d['close']=='16:00' and d['date']<today['date']})[-14:]
    if len(opens)!=14:
        raise ValueError('Incomplete prior calendar')
    symbols, provider = discover()
    if len(symbols)<300:
        raise ValueError(f'Only {len(symbols)} verified symbols')
    frozen = dict(provider=provider,window=today, feed=feed, prior=[t.isoformat() for t in opens],
                  volumes=history(symbols,opens,feed))
    ready = datetime.now(e.NY)
    if ready >= start:
        raise ValueError('Preparation crossed open')
    with path.open('x') as file:
        json.dump(dict(frozen, frozen_at=ready.isoformat()),file)
    return dict(provider=provider,prepared=len(symbols),session=today['date'],feed=feed)


def ratio(rows, start, n, prior):
    # Last completed five-minute block against identical prior clock blocks.
    if len(prior)!=14 or n<5 or n%5:
        return None
    sample = [d[n//5-1] for d in prior]
    if not all(v and isfinite(v) and v>0 for v in sample):
        return None
    times = [start+i*M for i in range(n-5,n)]
    if not all(t in rows and rows[t]['v']>0 for t in times):
        return None
    return sum(rows[t]['v'] for t in times)/mean(sample)


def watchlist(data, start, prior):
    ranks = {}
    for s, rows in data.items():
        rv = ratio(rows,start,5,prior[s])
        if rv and rv>=1 and sum(rows[start+i*M]['v']*rows[start+i*M]['c']
                               for i in range(5))>=100000:
            ranks[s] = rv
    return {s:ranks[s] for s in sorted(ranks,key=lambda x:(-ranks[x],x))[:50]}


def setup(bars, market, rv, minimum=1.25):
    if not f.combined_market(market) or rv is None or rv<minimum:
        return None
    last = bars[-1]
    if last['c']<=last['o'] or last['c']<=bars[-2]['c']:
        return None
    if market['breadth']>=.6 and market['advancing']==4:
        if last['c']>max(b['h'] for b in bars[-16:-1]):
            return 'trend_break'
    else:
        # Construct VWAP as of each completed bar, using a typical-price proxy.
        def vwap(seq):
            return sum((b['h']+b['l']+b['c'])*b['v'] for b in seq)/(3*sum(b['v'] for b in seq))
        if bars[-2]['c']<=vwap(bars[:-1])+1e-10 and last['c']>vwap(bars):
            return 'mixed_reclaim'
    return None


def execution_ok(bid, ask, limit, stop, cost):
    return (0 < bid < ask <= limit and round(ask-bid,6)<=.01
            and cost<=.2*(limit-stop)+1e-9)


def candidate(symbol, stamp, bars, market, rv, pattern, pre, tight):
    bid, ask = pre['bp'],pre['ap']
    spread = round(ask-bid,6)
    price = bars[-1]['c']
    stop = min(b['l'] for b in bars[-5:])
    plan = e.plan(dict(price=price,stop=stop),5000,e.MAX_EXPOSURE/e.MAX_POSITIONS)
    if not plan or not 0<bid<ask or spread<=0:
        return None
    limit = float(plan['limit_price'])
    stop = float(plan['stop_loss']['stop_price'])
    cost = max(.02,round(spread+.01,6))
    if tight and not execution_ok(bid,ask,limit,stop,cost):
        return None
    risk = round(100*(limit-stop))+ceil(100*cost-1e-9)+2
    qty = min(plan['qty'],int(100*e.RISK//risk))
    c = dict(symbol=symbol,decision=stamp.isoformat(),market=market,pattern=pattern,
             rvol=rv,entry=limit,stop=stop,target=float(plan['take_profit']['limit_price']),
             qty=qty,cost=cost,bid=bid,ask=ask)
    f.score(c,f.SEED)
    return c if qty and c['signal']=='qualified' else None


def simulate(c, rows, post, flatten, cutoff, adaptive):
    t = parse(c['decision'])
    entry, stop = c['entry'],c['stop']
    if not post:
        return dict(outcome='missing_update')
    if not stop < post['ap'] <= entry:
        return dict(outcome='ask_outside_limit')
    first = True
    while t<=cutoff:
        if t not in rows:
            return dict(outcome='missing_bar')
        b = rows[t]
        if first and not stop < b['o'] <= entry:
            return dict(outcome='open_outside_limit')
        reason, price = r.exit_on_bar(b['o'],b['l'],entry if first else b['h'],
                                       stop,c['target'],False,t>=flatten)
        if reason:
            return dict(outcome=reason,exit_minute=t.isoformat(),exit_price=price,
                        net=round((price-entry-c['cost'])*c['qty'],2))
        if adaptive and b['c']>=entry+(entry-c['stop']):
            # New stop applies next minute and never moves down.
            stop = max(stop,entry,round(b['c']-(entry-c['stop']),2))
        first = False
        t += M
    return dict(outcome='pending')


def arm(events, data, flatten, cutoff, tight, adaptive, retry):
    attempts, rejects = [], Counter()
    for symbol, stamp, bars, market, rv, pattern, pre, post in events:
        c = candidate(symbol,stamp,bars,market,rv,pattern,pre,tight)
        if not c:
            rejects['entry_screen'] += 1
            continue
        # Derive retry eligibility from admitted, already exited positions only.
        ledger = f.portfolio(dict(rows=attempts))
        prior = [x for x in ledger['closed'] if x['symbol']==symbol
                 and parse(x['exit_minute'])<stamp]
        if prior:
            last = prior[-1]
            if (not retry or len(prior)>=2 or last['net']<=0 or
                    stamp < parse(last['exit_minute'])+15*M or
                    bars[-1]['c']<=last['exit_price']):
                rejects['repeat'] += 1
                continue
            c['reentry'] = True
        c.update(simulate(c,data[symbol],post,flatten,cutoff,adaptive))
        attempts.append(c)
    book = f.portfolio(dict(rows=attempts))
    closed = book['closed']
    return dict(book,filters=dict(rejects),completed=len(closed),
                net_cents=sum(round(100*c['net']) for c in closed),
                stress_cents=sum(round(100*c['net'])-2*c['qty'] for c in closed))


def valid(b):
    return (all(isinstance(b.get(k),(int,float)) and isfinite(b[k]) and b[k]>0
                for k in ('o','h','l','c','v')) and
            b['l']<=min(b['o'],b['c'])<=max(b['o'],b['c'])<=b['h'])


def leaders(data, start):
    # Rank once after the opening five minutes, never by full-session activity.
    turnover = {}
    for s, rows in data.items():
        opening = [rows.get(start+i*M) for i in range(5)]
        if all(opening):
            turnover[s] = sum(b['v']*b['c'] for b in opening)
    return sorted(turnover,key=lambda s:(-turnover[s],s))[:21]


def impulse(symbol, stamp, data, ranked):
    # Earlier five-minute block ends before the candidate confirmation block.
    first, last = stamp-11*M, stamp-6*M
    peers = [s for s in ranked if s!=symbol][:20]
    moves = [data[s][last]['c']/data[s][first]['c']-1 for s in peers
             if first in data[s] and last in data[s]]
    if len(moves)<16:
        return None
    own = data[symbol][last]['c']/data[symbol][first]['c']-1
    from statistics import median
    return sum(m>0 for m in moves)>=.7*len(moves) and median(moves)-own>=.001


def lead_trial(events,data,start,flatten,cutoff):
    ranked = leaders(data,start)
    groups = {'confirmed':[], 'other':[]}
    missing = 0
    for event in events:
        flag = impulse(event[0],event[1],data,ranked)
        if flag is None:
            missing += 1
        else:
            groups['confirmed' if flag else 'other'].append(event)
    return dict(missing=missing, leaders=ranked,
                **{k:arm(v,data,flatten,cutoff,True,False,False) for k,v in groups.items()})


def pressure(rows):
    # Volume-weighted close location, a proxy rather than signed order flow.
    def signed(b):
        return ((2*b['c']-b['h']-b['l'])/(b['h']-b['l'])
                if b['h']>b['l'] else 0)
    return sum(b['v']*signed(b) for b in rows)/sum(b['v'] for b in rows)


def persistence_trial(events, data, prior, start, flatten, cutoff):
    groups = {k:[] for k in ('sustained','fresh','acceleration','both')}
    missing = 0
    for event in events:
        symbol,stamp,bars = event[:3]
        n = int((stamp-start)/M)
        previous = ratio(data[symbol],start,n-5,prior[symbol])
        if previous is None:
            missing += 1
            continue
        stable = previous>=1.25
        groups['sustained' if stable else 'fresh'].append(event)
        recent = pressure(bars[-5:])
        if recent>0 and recent>pressure(bars[-10:-5])+1e-10:
            groups['acceleration'].append(event)
            if stable:
                groups['both'].append(event)
    return dict(missing=missing,**{k:arm(v,data,flatten,cutoff,True,False,False)
                                 for k,v in groups.items()})


def scan(frozen, now, *, minute_data=None, quote_reader=None):
    w, feed, prior = frozen['window'],frozen['feed'],frozen['volumes']
    start, close = parse(w['open']),parse(w['close'])
    opens = [parse(t) for t in frozen['prior']]
    if (feed not in ('sip','iex') or now.date().isoformat()!=w['date']
            or not 300<=len(prior)<=500 or len(opens)!=14 or len({d.date() for d in opens})!=14 or max(opens)>=start
            or not parse(frozen['frozen_at']).date()==start.date() or parse(frozen['frozen_at'])>=start or set(prior).intersection(r.PROXIES)
            or any(not re.fullmatch('[A-Z]{1,5}', s) for s in prior)):
        raise ValueError('Stale or invalid universe')
    clock = now-(20*M if feed=='sip' else 0*M)
    cutoff = min(clock.replace(second=0,microsecond=0),close)-M
    if cutoff<start+4*M:
        raise ValueError('Await five completed minutes')
    data = (minutes(start,cutoff,feed,list(prior)+list(r.PROXIES))
            if minute_data is None else {s:dict(rows) for s,rows in minute_data.items()})
    if set(data)!=set(prior)|set(r.PROXIES):
        raise ValueError('Incorrect replay universe')
    if any(t<start or t>cutoff or (t-start)%M for rows in data.values() for t in rows):
        raise ValueError('Invalid replay minute')
    if minute_data is not None and quote_reader is None:
        raise ValueError('Replay requires an explicit quote reader')
    quote_reader = r.quote_pair if quote_reader is None else quote_reader
    for s, rows in data.items():
        data[s] = {t:b for t,b in rows.items() if valid(b)}
    indexes = {s:data.pop(s) for s in r.PROXIES}
    if not all(indexes.values()) or sum(bool(v) for v in data.values()) < .75*len(prior):
        raise ValueError('Insufficient market coverage')
    watch = watchlist(data,start,prior)
    events, counts, latest = [],Counter(),{}
    cohort = []
    probes = {str(k):Counter() for k in (125,115,110,100,95,85,75,0)}
    blocks = {}
    for n in range(5,1+int((cutoff+M-start)/M),5):
        stamp = start+n*M
        if stamp>=parse(w['entry_end']):
            break
        latest = {}
        for symbol in watch:
            rows = data[symbol]
            rv = ratio(rows,start,n,prior[symbol])
            latest[symbol] = rv
            if n<25 or stamp<parse(w['entry_start']) or stamp+timedelta(seconds=2)>clock:
                continue
            block = blocks.setdefault(stamp.isoformat(),Counter())
            def record(stage):
                block[stage] += 1
                if rv is None or rv>=1.25:
                    counts[stage] += 1
                for k, tally in probes.items():
                    if rv is None or 100*rv>=int(k):
                        tally[stage] += 1
            if rv is None:
                sample = [d[n//5-1] for d in prior[symbol]]
                record('missing_prior_volume' if not all(sample) else 'missing_current_volume')
                continue
            for k, tally in probes.items():
                if 100*rv<int(k):
                    tally['low_volume'] += 1
            if rv<1.25:
                counts['low_volume'] += 1
            block['valid'] += 1
            if rv>=1.25:
                block['pass125'] += 1
            bars = [rows[start+i*M] for i in range(n) if start+i*M in rows]
            if not 10<=bars[-1]['c']<=150:
                record('price')
                continue
            if (len(bars)<.8*n or sum(start+i*M in rows for i in range(15))<12 or
                    not all(stamp-i*M in rows for i in range(1,23))):
                record('coverage')
                continue
            market = r.decision_context(stamp-M,symbol,data,indexes)
            pattern = setup(bars,market,rv,minimum=0)
            if not pattern:
                record('missing_market' if not market else
                       'market_filter' if not f.combined_market(market) else 'pattern')
                if not market:
                    block['missing_proxy'] += int(any(stamp-M not in b or stamp-16*M not in b
                                                        for b in indexes.values()))
                continue
            pre,post,status = quote_reader(symbol,stamp,feed)
            if not pre:
                record(status)
                continue
            event = (symbol,stamp,bars,market,rv,pattern,pre,post)
            cohort.append(event)
            if rv>=1.25:
                events.append(event)
            record('quoted')
    comparisons = {}
    for k,tally in probes.items():
        subset = [ev for ev in cohort if 100*ev[4]>=int(k)]
        book = arm(subset,data,parse(w['flatten_start']),cutoff,True,False,False)
        trades = book['closed']
        comparisons[k]=dict(stages=tally,entry_rejections=book['filters'],
             portfolio=book['counts'],unpriced=book['unpriced'],completed=len(trades),
             net=sensitivity(book['net_cents'],sum(c['qty'] for c in trades)),
             trades=[(c['symbol'],round(c['net']*100),c['qty']) for c in trades])
    results = combinations(events,data,parse(w['flatten_start']),cutoff)
    if comparisons['125']['net']!=results['spread']['cost_grid_cents']:
        raise ValueError('Volume control mismatch')
    import bot2_timing
    timing = bot2_timing.report(events,data,indexes,frozen,cutoff,clock,quote_reader)
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,session=w['date'],feed=feed,
                provider=frozen.get('provider'),status='closed' if clock>=close else 'partial',through=cutoff.isoformat(),
                screened=len(data),available=sum(bool(v) for v in data.values()),
                watch=watch,latest_entry_rvol=latest,skipped=counts,events=len(events),
                persistence=persistence_trial(events,data,prior,start,parse(w["flatten_start"]),cutoff),
                lead_trial=lead_trial(events,data,start,parse(w['flatten_start']),cutoff),
                volume_probe=dict(blocks=blocks,levels=comparisons),timing=timing,variants=results)


EXTRA_CENTS = (0, 1, 2, 3, 5)


def sensitivity(net_cents, shares):
    """Round trip, applied once per share. Never feed back into sizing or selection."""
    return {str(k):net_cents-k*shares for k in EXTRA_CENTS}


def combinations(events, data, flatten, cutoff):
    variants = dict(reference=(False,False,False),spread=(True,False,False),
                    trail=(False,True,False),retry=(False,False,True),
                    spread_trail=(True,True,False),spread_retry=(True,False,True),
                    trail_retry=(False,True,True),combined=(True,True,True))
    results = {}
    for pattern in (None,'trend_break','mixed_reclaim'):
        selected = [x for x in events if pattern is None or x[5]==pattern]
        prefix = pattern+'_' if pattern else ''
        for name, flags in variants.items():
            result = arm(selected,data,flatten,cutoff,*flags)
            shares = sum(c['qty'] for c in result['closed'])
            result['shares'] = shares
            result['cost_grid_cents'] = sensitivity(result['net_cents'],shares)
            results[prefix+name] = result
    for result in results.values():
        for key in ('completed','net_cents','stress_cents'):
            result['delta_'+key] = result[key]-results['reference'][key]
    return results


def summary(trades):
    import bot2_spread_study as study
    stats = study.metrics(trades)
    shares = sum(q for _,_,_,q in trades)
    return dict(stats,shares=shares,cost_grid_cents=sensitivity(stats['net'],shares),
                break_even_extra_cents=stats['net']/shares if shares else None)


def replay_execution(paths):
    """Apply just the quote filter to archived, previously qualified setups."""
    import bot2_spread_study as study
    days = study.read_days(paths)
    report = {}
    for label, start, end in [('early','2026-01-01','2026-09-16'),
                              ('later','2026-09-17','2026-12-16'),
                              ('observed','2026-12-17','2026-12-21'),
                              ('new','2026-12-22','9999-12-31')]:
        sample = {k:v for k,v in days.items() if start<=k<=end}
        if not sample:
            continue
        base, counts = study.replay(sample,lambda c:True)
        tight, filtered = study.replay(sample,lambda c:execution_ok(
            c['bid'],c['ask'],c['entry'],c['stop'],c['cost']))
        report[label] = dict(sessions=len(sample),through=max(sample),
            base=dict(completed=len(base),unknown=counts['unknown'],**summary(base)),
            tight=dict(completed=len(tight),unknown=filtered['unknown'],**summary(tight)),
            delta=study.metrics(tight+[(d,s,-n,-q) for d,s,n,q in base]))
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['prepare','scan'])
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('--feed',choices=['iex','sip'],default='iex')
    args = parser.parse_args()
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Explicit read-only mode required')
    now = datetime.now(e.NY)
    if args.action=='prepare':
        report = prepare(now,args.snapshot,args.feed)
    else:
        report = scan(json.loads(args.snapshot.read_text()),now)
    print(json.dumps(report,sort_keys=True,allow_nan=False))


if __name__=='__main__':
    main()
