"""Native 5-minute technical challenger: offline, not an execution engine.

Keep existing risk/price/cost guards and exact SPY one-minute volatility at
the lagged market endpoints. This is a new timeframe hypothesis, not an
equivalent version of the original minute signals. No networking or orders.
"""
from collections import Counter
from math import isfinite, sqrt, floor, ceil
from statistics import mean
from bot2_crossfeed_asof import M, _dt, _index, _at
from bot2_native_context_rolling50 import (
    STEP, SOURCE, MIN_PEERS, native_decisions, _context, _native_index,
    _native_at, _price,
)
from bot2_native_target_support import _index_history, _bar, MIN_BLOCKS
from bot2_ranked_data_challenger import freeze, digest
from bot2_coherent_input_shadow import _quote_index, _quote
from bot2_data_cohort import positive
from bot2_peer_breadth import classify, counts, totals
from bot2_moomoo_readonly import BENCHMARKS
from bot2_technicals import smooth

VERSION='native_5min_confirm_v1'
REGULAR_DAYS=('2027-01-04','2027-01-05','2027-01-06','2027-01-07','2027-01-08')
COSTS=(0,1,2,3,5)
MIN_RVOL=1.25
MIN_BARS=5
EPS=1e-10


def vwap(bars):
    return sum((h+l+c)*v/3 for (o,h,l,c),v in bars)/sum(v for _,v in bars)


def features(bars, prior, relative, regime):
    """One locked set: EMA2/4 (~10/20m), RSI3/ATR3 (~15m), session native
    typical-price VWAP proxy, two-candle confirmed 15m breakout/reclaim.
    Prior volumes must be same IEX native clock bin for all 14 regular days.
    Actual indicators are intentionally NOT one-minute equivalents.
    """
    if (not isinstance(bars,(list,tuple)) or not MIN_BARS<=len(bars)<=77 or
        any(not isinstance(b,(list,tuple)) or len(b)!=2 or
            not isinstance(b[0],(list,tuple)) or len(b[0])!=4 or
            _price(dict(zip(('o','h','l','c'),b[0]))) is None or
            not positive(b[1]) for b in bars)):
        return dict(status='native_history_missing')
    if not isinstance(prior,(list,tuple)) or len(prior)!=14 or not all(map(positive,prior)):
        return dict(status='prior_volume_missing')
    if type(relative) not in (int,float) or not isfinite(relative) or regime not in ('trend','mixed'):
        return dict(status='market_unknown')
    close=[p[3] for p,v in bars]
    last,signal=bars[-1][0],bars[-2][0]
    fast=smooth(close,2,2/3)
    slow=smooth(close,4,2/5)
    diffs=[b-a for a,b in zip(close,close[1:])]
    gain=smooth([max(0,x) for x in diffs],3,1/3)
    loss=smooth([max(0,-x) for x in diffs],3,1/3)
    rsi=100*gain/(gain+loss) if gain+loss else 50
    tr=[max(p[1],prev)-min(p[2],prev) for (p,v),prev in zip(bars[1:],close)]
    atr=smooth(tr,3,1/3)
    vw=vwap(bars)
    rvol=bars[-1][1]/mean(prior)
    # The penultimate candle must be the actual breach. The last completed
    # candle confirms only if it closes higher, remains above the breach and
    # is itself positive. No first-touch or future confirmation.
    if regime=='trend':
        level=max(p[1] for p,v in bars[-5:-2])
        trigger=close[-3]<=level<signal[3]
    else:
        level=vwap(bars[:-2])
        trigger=close[-3]<=level and signal[3]>vwap(bars[:-1])
    confirmed=(trigger and signal[3]>signal[0] and last[3]>last[0]
               and last[3]>signal[3] and last[3]>level and last[3]>vw)
    checks=dict(price=10<=last[3]<=150,relative=relative>0,volume=rvol>=MIN_RVOL,
                vwap=last[3]>vw,trend=last[3]>fast>slow,
                momentum=50<=rsi<=75,extension=atr>0 and last[3]-fast<=2*atr,
                confirmation=confirmed)
    return dict(status='technical_candidate' if all(checks.values()) else 'technical_reject',
                reasons=[k for k,v in checks.items() if not v],ema2=fast,ema4=slow,
                rsi3=rsi,atr3=atr,vwap_proxy=vw,rvol=rvol,pattern=regime+'_confirmed')


def _quote_screen(qi,name,d,bars):
    if _quote(qi,name,d)!='fresh':return 'quote_missing_or_stale'
    available=[(t,r,q) for t,r,q in qi[name] if r<d and t<d]
    q=max(available,key=lambda x:(x[0],x[1]))[2]
    bid,ask=q['bp'],q['ap']
    price=bars[-1][0][3]
    # Same fixed current expanded 'spread' arm entry screen and risk budget.
    # Native last full five-minute low is time-scale-specific and five
    # minutes old, not a live stop. No allocation, fills or orders here.
    limit=round(price*1.001,2);stop=round(bars[-1][0][2],2)
    if not 0<stop<limit or not 0<bid<ask<=limit:return 'entry_or_stop_screen'
    spread=round(ask-bid,6);cost=max(.02,round(spread+.01,6))
    if spread>.01 or cost>.2*(limit-stop)+1e-9:return 'spread_or_cost_screen'
    risk=round(100*(limit-stop))+ceil(100*cost-1e-9)+2
    target=round(limit+3*(limit-stop),2)
    if (limit-stop+cost+.01)/(target-stop)>.5+EPS:return 'payoff_screen'
    qty=min(floor(min(25/(limit-stop),400/limit,1000/limit)),2500//risk)
    return 'candidate_only' if qty>0 else 'risk_budget_screen'


def review(snapshot,published,prior_dates,decision,selection_at,audit_at,context_receipts,
           history_receipts,spy_minute_receipts,quotes,*,prior_native_verified=False):
    """Aggregate-only funnel from fixed predecision rolling list.
    Authenticate input artifacts/request clocks externally; a provenance flag
    is not proof. No after-cutoff revisions, outcomes, or SIP in signal inputs.
    """
    p=freeze(snapshot,published,prior_dates)
    o,c,d,s,a=map(_dt,(p['opening'],p['closing'],decision,selection_at,audit_at))
    if d not in native_decisions(snapshot) or not d-STEP<s<d<=a<=c+24*60*M:
        raise ValueError('invalid causal decision')
    roster=p['ranked'];allnames=set(roster)|set(BENCHMARKS)
    signs,returns,_,_,selected,_,_=_context(p,o,c,d,s,s,context_receipts)
    ci=_native_index(context_receipts,allnames,o,c,s)
    names=set(selected)
    h=None if history_receipts is None else _index_history(history_receipts,names,o,c,a)
    q=None if quotes is None else _quote_index(quotes,names,o,a)
    if spy_minute_receipts is not None and (not isinstance(spy_minute_receipts,(list,tuple)) or
        len(spy_minute_receipts)>390*6 or any(not isinstance(r,dict) or r.get('source')!='iex'
            or r.get('symbol')!='SPY' for r in spy_minute_receipts)):
        raise ValueError('only same-source SPY minute guard data')
    mi=None if spy_minute_receipts is None else _index(spy_minute_receipts,{'SPY'},o,c,a)[0]
    spy=None if mi is None else [_at(mi,'iex','SPY',d-(21-j)*M,'open',d)[1] for j in range(16)]
    # Preserve exact original minute volatility calculation, simply on the
    # native context's matched earlier 15-minute interval. SPY native minute
    # endpoints must agree rather than substituting a different series.
    vol=None
    if spy is not None and all(x is not None for x in spy):
        closes=[x[3] for x in spy]
        anchors=tuple(_native_at(ci,'SPY',t,s)[1] for t in (d-25*M,d-10*M))
        if (closes[0],closes[-1])==anchors:
            vol=sqrt(sum((b/a-1)**2 for a,b in zip(closes,closes[1:])))
    n=int((d-STEP-o)//STEP)
    observed=totals(roster,signs)
    benchmark_known=all(x in returns for x in BENCHMARKS)
    advancing=sum(signs[b]==1 for b in BENCHMARKS)
    funnel=Counter();reasons=Counter()
    for name in selected:
        if n<max(MIN_BARS,MIN_BLOCKS):
            funnel['insufficient_history_time']+=1;continue
        if h is None:
            funnel['native_history_unavailable']+=1;continue
        bars=[_bar(h,name,o+j*STEP,d) for j in range(n)]
        if not all(bars):
            funnel['native_history_missing']+=1;continue
        if tuple(_native_at(ci,name,t,s)[1] for t in (d-25*M,d-10*M))!=(bars[-4][0][3],bars[-1][0][3]):
            funnel['native_endpoint_revision_conflict']+=1;continue
        if prior_native_verified is not True:
            funnel['prior_native_provenance_unverified']+=1;continue
        hist=[row[n-1] for row in snapshot['volumes'][name]]
        if not all(map(positive,hist)):
            funnel['prior_volume_missing']+=1;continue
        npeer,obs,adv=counts(roster,signs,name,observed)
        if not benchmark_known or name not in returns or obs<MIN_PEERS or vol is None:
            funnel['market_unknown']+=1;continue
        breadth50=classify(npeer,obs,adv,50)
        breadth60=classify(npeer,obs,adv,60)
        if breadth50=='unknown' or (advancing==4 and breadth60=='unknown' and breadth50=='pass'):
            funnel['market_unknown']+=1;continue
        relative=returns[name]-returns['IWM']
        if not (breadth50=='pass' and advancing>=3 and signs['IWM']==1
                and relative>0 and vol<=.003):
            funnel['market_reject']+=1;continue
        regime='trend' if advancing==4 and breadth60=='pass' else 'mixed'
        f=features(bars,hist,relative,regime)
        if f['status']!='technical_candidate':
            funnel[f['status']]+=1;reasons.update(f.get('reasons',()));continue
        if q is None:
            funnel['quote_archive_unavailable']+=1;continue
        funnel[_quote_screen(q,name,d,bars)]+=1
    if sum(funnel.values())!=len(selected):raise AssertionError('selection denominator')
    return dict(version=VERSION,session=p['session'],decision=d.isoformat(),selected_count=len(selected),
                selection_sha256=digest(selected),shortfall=50-len(selected),native_blocks=n,
                benchmark_known=benchmark_known,known_market_directions=observed[1],
                matched_spy_minute_volatility_observed=vol is not None,
                prior_native_verified=prior_native_verified is True,status_counts=dict(funnel),
                technical_reasons=dict(reasons),candidate_only_count=funnel['candidate_only'],
                later_outcomes=None,portfolio_allocation_verified=False,execution_admitted=False,
                orders_submitted=0)


def prior_support(snapshot,published,prior_dates):
    """Actual prior-only volume availability; no prices, returns or current
    rolling selection inferred. Counts on exact lagged eligible clock bins."""
    p=freeze(snapshot,published,prior_dates);o=_dt(p['opening'])
    bins=[int((d-STEP-o)//STEP)-1 for d in native_decisions(snapshot)
          if (d-STEP-o)//STEP>=MIN_BARS]
    out={}
    for label,names in (('universe',p['ranked']),('prior50',p['eligible'][:50]),
                        ('original26',p['original_cohort'])):
        counts_by_bin=[sum(all(positive(row[j]) for row in snapshot['volumes'][s]) for s in names)
                       for j in bins]
        out[label]=dict(names=len(names),slots=len(names)*len(bins),
                        complete_prior14=sum(counts_by_bin),minimum=min(counts_by_bin,default=None),
                        maximum=max(counts_by_bin,default=None))
    return dict(version=VERSION,session=p['session'],decisions=len(bins),groups=out,
                prior_only=True,rolling_support_unknown=True,prices_and_outcomes_available=False)
