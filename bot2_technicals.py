"""Pre-decision research only. Score components are not calibrated probabilities."""
from collections import defaultdict
from statistics import mean


def smooth(values, n, alpha):
    v = mean(values[:n])
    for point in values[n:]:
        v += alpha*(point-v)
    return v


def analyze(bars, c):
    if len(bars)<22 or any(b['v']<=0 for b in bars):
        return dict(reasons=['insufficient_bars'],score=None)
    closes = [b['c'] for b in bars]
    price = closes[-1]
    fast = smooth(closes,9,.2)
    slow = smooth(closes,21,2/22)
    changes = [b-a for a,b in zip(closes,closes[1:])]
    gain = smooth([max(d,0) for d in changes],14,1/14)
    loss = smooth([max(-d,0) for d in changes],14,1/14)
    rsi = 100*gain/(gain+loss) if gain+loss else 50
    tr = [max(b['h'],p)-min(b['l'],p) for b,p in zip(bars[1:],closes)]
    atr = smooth(tr,14,1/14)
    vwap = sum((b['h']+b['l']+b['c'])*b['v']/3 for b in bars)/sum(b['v'] for b in bars)
    relative = c['market']['relative']
    dollars = sum(b['v']*b['c'] for b in bars[-5:])
    # Local highs require two completed lower bars on either side.
    peaks = [bars[i]['h'] for i in range(2,len(bars)-2)
             if bars[i]['h']>c['entry'] and all(bars[i]['h']>bars[i+j]['h'] for j in (-2,-1,1,2))]
    ceiling = min(peaks,default=None)
    room = min(1,(ceiling-c['entry'])/(c['target']-c['entry'])) if ceiling else 1
    checks = dict(vwap=price>vwap,trend=price>fast>slow,
                  momentum=50<=rsi<=75,extension=atr>0 and price-fast<=2*atr,
                  volume=c['rvol']>=1.25,relative=relative>0)
    # Cap contributions so one outlier cannot dominate a simultaneous tie.
    score = sum((min(1,max(0,relative/.01)),min(1,dollars/1000000),
                 room,min(1,c['rvol']/3)))*25
    return dict(vwap=vwap,ema9=fast,ema21=slow,rsi14=rsi,atr14=atr,
                relative=relative,dollar_volume=dollars,resistance=ceiling,
                room_to_target=room,score=round(score,4),
                reasons=[k for k,passed in checks.items() if not passed])


def screen(candidates, ranked=False):
    batches = defaultdict(list)
    for c in candidates:
        if 'signal' in c and not c['technicals']['reasons']:
            batches[c['decision']].append(c)
    result = []
    for stamp in sorted(batches):
        batch = sorted(batches[stamp],key=lambda c:(-c['technicals']['score'],c['symbol']))
        result.extend(batch[:1] if ranked else batch)
    return result
