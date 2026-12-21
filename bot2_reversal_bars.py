"""Independent, offline one-minute reversal research. No network or order interface."""
from statistics import mean
from math import isfinite
from collections import Counter
import bot2_expansion as x

M=x.M


def detect(start,stamp,rows,prior,market,rv):
    # Only fully completed regular-session bars. Require exactly 14 prior same-clock returns.
    if (stamp<start+30*M or stamp>=start+345*M or (stamp-start)%M or
        len(prior)!=14 or any(d>=start.date() for d in prior)):
        return 'history'
    if not market or x.parse(market['as_of'])!=stamp-M:
        return 'context'
    if not x.f.combined_market(market) or rv is None or not isfinite(rv) or rv<1.25:
        return 'market_or_volume'
    bars=[rows.get(start+i*M) for i in range((stamp-start)//M)]
    if not all(b and x.valid(b) for b in bars):
        return 'missing_bar'
    scale=[p.get((stamp-M).time()) for p in prior.values()]
    if any(v is None or not isfinite(v) for v in scale):
        return 'history'
    noise=mean(abs(v) for v in scale)
    opening=bars[0]['o']
    previous=bars[-16]['c']
    last=bars[-1]
    if not (10<=last['c']<=150 and noise>0 and previous/opening-1<=-noise
            and previous<last['c']<opening):
        return 'no_reversal'
    before=x.pressure(bars[-10:-5])
    now=x.pressure(bars[-5:])
    if not (before<=0<now and last['c']>max(last['o'],bars[-2]['h'])):
        return 'unconfirmed'
    return 'confirmed'


def replay(start,cutoff,flat,data,history,prior_vol,contexts,quotes):
    # Caller supplies a single feed's historical snapshots. Never synthesize an update.
    if (cutoff.date()!=start.date() or flat.date()!=start.date() or
            flat!=start+360*M or cutoff>=start+390*M or cutoff<start):
        raise ValueError('Expected regular session')
    if start.hour!=9 or start.minute!=30 or start.second or start.utcoffset() is None:
        raise ValueError('Expected aware 09:30 local open')
    events=[]
    counts=Counter()
    for n in range(30,min(345,(cutoff-start)//M+1)):
        at=start+n*M
        for s,rows in sorted(data.items()):
            market=contexts.get((s,at))
            volumes=prior_vol.get(s,{})
            if (not isinstance(volumes,dict) or set(volumes)!=set(history.get(s,{}))
                    or len(volumes)!=14 or any(len(v)<n//5 for v in volumes.values())):
                counts['history']+=1
                continue
            rv=x.ratio(rows,start,n//5*5,list(volumes.values()))
            reason=detect(start,at,rows,history.get(s,{}),market,rv)
            counts[reason]+=1
            if reason!='confirmed':
                continue
            pre,post,status=x.r.split_quotes(sorted(quotes.get((s,at),[]),key=lambda q:x.parse(q['t'])),at)
            if not pre:
                counts[status]+=1
                continue
            prefix=[rows[start+i*M] for i in range(n)]
            events.append((s,at,prefix,market,rv,'pressure_reversal',pre,post))
    return dict(stages=counts,book=x.arm(events,data,flat,cutoff,True,False,False))
