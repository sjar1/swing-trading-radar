"""Isolated same-feed recovery experiments. No order path, no workflow integration.

Capture requires an existing pre-open snapshot, a completed session, and the
existing read-only data credentials. Offline replay requires the saved input
bundle. Keep these experimental 24-variant matrices apart from the collector
reference, bridge and legacy archives.
"""
import argparse
import hashlib
import json
import os
from collections import Counter
from datetime import datetime
from math import isfinite
from pathlib import Path
from statistics import mean

import bot2_expansion as x
import bot2_bridge as bridge

M = x.M
STEP = 5*M
P = x.r.PROXIES
POLICIES = {
    'native14': (14, 1.25, False),
    'native12': (12, 1.25, False),
    'native12_rvol110': (12, 1.10, False),
    'native12_pressure': (12, 1.25, True),
}


def history_mean(prior, index, minimum):
    if len(prior) != 14 or not 0 <= index < 78 or any(len(d) != 78 for d in prior):
        return None
    known = [d[index] for d in prior if type(d[index]) in (int,float)
             and isfinite(d[index]) and d[index] > 0]
    return (mean(known), len(known)) if len(known) >= minimum else None


def volume(native, minutes, prior, start, stamp, minimum):
    n = int((stamp-start)/STEP)
    if n < 1 or stamp != start+n*STEP:
        return None, 'unaligned'
    baseline = history_mean(prior,n-1,minimum)
    if baseline is None:
        return None, 'missing_prior'
    bar = native.get(stamp-STEP)
    if not bar or not x.valid(bar):
        return None, 'missing_native'
    recent = [minutes.get(stamp-i*M) for i in range(5,0,-1)]
    if all(b and x.valid(b) for b in recent):
        if abs(sum(b['v'] for b in recent)-bar['v']) > 1e-8:
            return None, 'volume_conflict'
        aggregate=(recent[0]['o'],max(b['h'] for b in recent),
                   min(b['l'] for b in recent),recent[-1]['c'])
        if any(abs(a-bar[k])>1e-8 for a,k in zip(aggregate,('o','h','l','c'))):
            return None, 'price_conflict'
        source = 'minute_agrees'
    else:
        source = 'native_only'
    return bar['v']/baseline[0], source


def watchlist(native, minutes, prior, start, minimum):
    ranks = {}
    for s, history in prior.items():
        rv, _ = volume(native[s],minutes[s],history,start,start+STEP,minimum)
        if rv is None or rv < 1:
            continue
        row = native[s][start]
        if row['v']*row['c'] >= 100000:
            ranks[s] = rv
    return sorted(ranks,key=lambda s:(-ranks[s],s))[:50]


def repair_minutes(data, replacement, start, cutoff):
    """Same feed and interval only. Quarantine conflicts in repaired data."""
    result = {s:dict(rows) for s,rows in data.items()}
    counts = Counter()
    for s, rows in replacement.items():
        if s not in result:
            raise ValueError('Unexpected repair symbol')
        for t,b in rows.items():
            if not start <= t <= cutoff or (t-start)%M or not x.valid(b):
                counts['invalid'] += 1
                continue
            old = result[s].get(t)
            if old is not None and x.valid(old):
                if any(old[k]!=b[k] for k in ('o','h','l','c','v')):
                    counts['conflict'] += 1
                    del result[s][t]
                continue
            result[s][t] = b
            counts['recovered'] += 1
    return result, counts


def native_market(native, minutes, symbol, stamp):
    def change(s):
        a,b = native[s].get(stamp-4*STEP),native[s].get(stamp-STEP)
        if a and b:
            return b['c']/a['c']-1
    moves = {s:change(s) for s in P}
    ticks = [minutes['SPY'].get(stamp-i*M) for i in range(16,0,-1)]
    own = change(symbol)
    if None in moves.values() or own is None or not all(ticks):
        return None
    peers = [change(s) for s in native if s not in P and s != symbol]
    known = [v for v in peers if v is not None]
    if len(known)<max(5,.75*len(peers)):
        return None
    vol = sum((b['c']/a['c']-1)**2 for a,b in zip(ticks,ticks[1:]))**.5
    return dict(as_of=(stamp-M).isoformat(),returns=moves,
                advancing=sum(v>0 for v in moves.values()),breadth=sum(v>0 for v in known)/len(known),
                relative=own-moves['IWM'],volatility=vol,peers=len(known))


def signal(bars,market,recent,pressure):
    # Native breakout horizon is 15 minutes, not 15 five-minute bars.
    # Last two actual minute bars must confirm the direction.
    if len(bars)<5 or not x.f.combined_market(market) or len(recent)!=2 or not all(recent):
        return None
    last = bars[-1]
    if (not 10<=last['c']<=150 or last['c']<=last['o'] or
            recent[-1]['c']<=max(recent[-1]['o'],recent[-2]['c']) or
            recent[-1]['c']!=last['c']):
        return None
    if pressure and not (x.pressure(bars[-1:])>0 and x.pressure(bars[-1:])>x.pressure(bars[-2:-1])):
        return None
    if market['breadth']>=.6 and market['advancing']==4:
        return 'trend_break' if last['c']>max(b['h'] for b in bars[-4:-1]) else None
    def vwap(seq):
        return sum(b['v']*(b['h']+b['l']+b['c']) for b in seq)/(3*sum(b['v'] for b in seq))
    if bars[-2]['c']<=vwap(bars[:-1]) and last['c']>vwap(bars):
        return 'mixed_reclaim'
    return None


def evaluate(frozen, cutoff, native, minutes, quote, policy):
    minimum, threshold, pressure = POLICIES[policy]
    w,prior,feed = frozen['window'],frozen['volumes'],frozen['feed']
    start,end,flat,close = [x.parse(w[k]) for k in ('open','entry_end','flatten_start','close')]
    if cutoff!=close-M:
        raise ValueError('Expected full closed session cutoff')
    expected_minutes=int((close-start)/M)
    expected_native=int((close-start)/STEP)
    watch = watchlist(native,minutes,prior,start,minimum)
    counts,events = Counter(),[]
    assessed_blocks=0
    for n in range(5,1+(cutoff-start)//STEP):
        stamp = start+n*STEP
        if stamp>=end or stamp<x.parse(w['entry_start']):
            continue
        assessed_blocks+=1
        for s in watch:
            rv,source = volume(native[s],minutes[s],prior[s],start,stamp,minimum)
            if rv is None:
                counts[source]+=1
                continue
            counts['input_'+source]+=1
            if rv<threshold:
                counts['low_volume']+=1
                continue
            bars = [native[s].get(start+i*STEP) for i in range(n)]
            if not all(bars):
                counts['missing_native_prefix']+=1
                continue
            ctx = native_market(native,minutes,s,stamp)
            if ctx is None:
                counts['missing_market']+=1
                continue
            recent = [minutes[s].get(stamp-i*M) for i in (2,1)]
            if not all(recent):
                counts['missing_confirmation']+=1
                continue
            pattern = signal(bars,ctx,recent,pressure)
            if not pattern:
                counts['pattern_or_market']+=1
                continue
            pre,post,status = quote(s,stamp,feed)
            if not pre:
                counts[status]+=1
                continue
            # candidate uses the last five bars for stop. One native bar covers
            # the intended five minutes exactly. The prior sequence is used
            # only for signal calculation, with no fabricated minute bars.
            events.append((s,stamp,bars[-1:],ctx,rv,pattern,pre,post))
            counts['quoted']+=1
    return dict(mode='PAPER_DRY_RUN',orders_submitted=0,session=w['date'],feed=feed,
                status='closed',through=cutoff.isoformat(),policy=policy,
                screened=len(prior),available=sum(bool(native[s]) for s in prior),
                coverage=dict(watch_count=len(watch),expected_volume_checks=assessed_blocks*len(watch),
                              expected_minutes=expected_minutes,expected_native=expected_native,
                              native_complete=sum(len(native[s])==expected_native for s in prior),
                              minute_complete=sum(len(minutes[s])==expected_minutes for s in prior)),
                watch=watch,events=len(events),skipped=counts,
                variants=x.combinations(events,minutes,flat,cutoff))


def validate(frozen,native,minutes):
    w = frozen['window']
    start,close = map(x.parse,(w['open'],w['close']))
    cutoff = close-M
    prior=frozen['volumes']
    opens=[x.parse(t) for t in frozen['prior']]
    names=set(prior)|set(P)
    if (frozen['feed'] not in ('iex','sip') or set(native)!=names or set(minutes)!=names
            or set(prior).intersection(P) or not 300<=len(prior)<=500
            or len(opens)!=14 or len({t.date() for t in opens})!=14
            or max(opens)>=start or x.parse(frozen['frozen_at']).date()!=start.date()
            or x.parse(frozen['frozen_at'])>=start or start.date().isoformat()!=w['date']):
        raise ValueError('Invalid frozen inputs')
    for data,step in ((native,STEP),(minutes,M)):
        if any(t<start or t+step>close or (t-start)%step or not x.valid(b)
               for rows in data.values() for t,b in rows.items()):
            raise ValueError('Invalid completed bar')
    return cutoff


def compare(frozen,native,minutes,quote,original_minutes=None):
    cutoff=validate(frozen,native,minutes)
    # Use a logical close clock so delayed SIP evaluation ends at the same cutoff.
    now=cutoff+M+(20*M if frozen['feed']=='sip' else 0*M)
    def baseline(data):
        try:
            return x.scan(frozen,now,minute_data=data,quote_reader=quote)
        except ValueError as exc:
            if str(exc)!='Insufficient market coverage':
                raise
            return dict(status='unavailable',reason=str(exc))
    original=baseline(minutes if original_minutes is None else original_minutes)
    repaired=baseline(minutes) if original_minutes is not None else original
    experiments={k:evaluate(frozen,cutoff,native,minutes,quote,k) for k in POLICIES}
    snapshot_id=hashlib.sha256(json.dumps(frozen,sort_keys=True,separators=(',',':'),
                                          allow_nan=False).encode()).hexdigest()
    for report in (original,repaired,*experiments.values()):
        report.update(snapshot_id=snapshot_id,frozen_at=frozen['frozen_at'],
                      prior=frozen['prior'],window=frozen['window'])
    return dict(reference=original,repaired_reference=repaired,experiments=experiments)


def pack(data):
    return {s:{t.isoformat():b for t,b in rows.items()} for s,rows in data.items()}


def unpack(data):
    return {s:{x.parse(t):b for t,b in rows.items()} for s,rows in data.items()}


def quote_key(s,t,feed):
    return '/'.join((feed,s,t.isoformat()))


def replay(bundle):
    if bundle['mode']!='PAPER_DRY_RUN' or bundle['orders_submitted']!=0:
        raise ValueError('Expected read-only capture')
    def quote(s,t,feed):
        key=quote_key(s,t,feed)
        if key not in bundle['quotes']:
            return None,None,'quote_not_captured'
        return bundle['quotes'][key]
    original=unpack(bundle['original_minutes']) if 'original_minutes' in bundle else None
    return compare(bundle['frozen'],unpack(bundle['native']),unpack(bundle['minutes']),quote,original)


def capture(frozen,now):
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Explicit dry-run required')
    w=frozen['window']
    start,close=map(x.parse,(w['open'],w['close']))
    if now.date()!=start.date() or now<close+21*M:
        raise ValueError('Capture after delayed close on same date')
    feed=frozen['feed']
    cutoff=close-M
    names=sorted(frozen['volumes'])+list(P)
    native=bridge.five(names,start,cutoff,feed)
    raw=x.minutes(start,cutoff,feed,names)
    minutes={s:{t:b for t,b in rows.items() if x.valid(b)} for s,rows in raw.items()}
    # At most 54 symbols, one extra same-feed read per symbol, determined
    # solely by opening information and benchmark identity.
    focus=watchlist(native,minutes,frozen['volumes'],start,12)+list(P)
    original=minutes
    minutes,repair=repair_minutes(minutes,x.minutes(start,cutoff,feed,focus),start,cutoff)
    quotes={}
    def quote(s,t,feed):
        key=quote_key(s,t,feed)
        if key not in quotes:
            quotes[key]=x.r.quote_pair(s,t,feed)
        return quotes[key]
    result=compare(frozen,native,minutes,quote,original)
    bundle=dict(mode='PAPER_DRY_RUN',orders_submitted=0,frozen=frozen,
                native=pack(native),minutes=pack(minutes),original_minutes=pack(original),
                quotes=quotes,repair=repair)
    return bundle,result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['capture','replay'])
    parser.add_argument('input',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--bundle',type=Path)
    args=parser.parse_args()
    data=json.loads(args.input.read_text())
    if args.action=='capture':
        if args.bundle is None:
            parser.error('capture requires --bundle')
        bundle,result=capture(data,datetime.now(x.e.NY))
        with args.bundle.open('x') as file:
            json.dump(bundle,file,allow_nan=False)
    else:
        result=replay(data)
    with args.output.open('x') as file:
        json.dump(result,file,allow_nan=False)
