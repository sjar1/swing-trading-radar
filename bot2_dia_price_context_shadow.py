"""DIA price-direction-only challenger. Research only, no network or orders.

The fixed expanded scanner requires positive OHLCV globally, but the DIA
component of decision_context consumes only two closing prices 15m apart.
Keep the original gate unchanged. A Tiingo reference is never stock volume,
VWAP, national BBO, or a replacement for any peer/execution guard.

Compare a whole same-source pair of completed minute rows as observed before
a declared shadow cutoff; never join endpoints across vendors. The later
mature SIP pair is for scoring only. Receipt time establishes availability,
not vendor finality. Both Tiingo minute label hypotheses stay separate.
"""
from datetime import timedelta
from math import isfinite
from bot2_data_confidence import timestamp

M = timedelta(minutes=1)
S = timedelta(seconds=1)
LABELS = ('open', 'close')
PROXIES = ('DIA', 'SPY', 'QQQ', 'IWM')
TOL = .0001


def _num(x):
    return type(x) in (int, float) and isfinite(x)


def _valid(row, zero=False):
    if not isinstance(row, dict):
        return False
    o, h, l, c, v = (row.get(k) for k in ('o','h','l','c','v'))
    return (all(_num(x) and x > 0 for x in (o,h,l,c)) and
            l <= min(o,c) <= max(o,c) <= h and _num(v) and
            (v >= 0 if zero else v > 0))


def _pair(receipt, source, d, mode, cutoff, mature=False):
    """One bounded timestamped response; both endpoints exact. No raw output."""
    if receipt is None:
        return None, 'missing', (None, None)
    if receipt.get('source') != source or receipt.get('symbol') != 'DIA':
        raise ValueError('wrong receipt scope')
    req, rec = map(timestamp, (receipt['requested_at'],receipt['received_at']))
    if not req <= rec or (mature and req < d+20*M):
        raise ValueError('invalid receipt chronology')
    # Do not accept data fetched before the target minute closed or
    # received exactly at/after the decision audit cutoff.
    if req < d or rec >= cutoff:
        return None, 'not_asof', (None, None)
    rows = receipt['rows']
    if not isinstance(rows, dict) or len(rows) > 390:
        raise ValueError('unbounded rows')
    mapped = {}
    for key, value in rows.items():
        t = timestamp(key)
        if t in mapped or t.second or t.microsecond:
            raise ValueError('ambiguous minute label')
        mapped[t] = value
    shift = M if mode == 'close' else 0*M
    a,b = (mapped.get(x+shift) for x in (d-16*M,d-M))
    vals = []
    for row in (a,b):
        if row is None:
            vals.append(None)
        elif _valid(row, zero=(source=='tiingo')):
            vals.append(row['c'])
        else:
            return None, 'invalid', (None,None)
    if None in vals:
        return None, 'missing_endpoint', tuple(vals)
    return (vals[1]>vals[0])-(vals[1]<vals[0]), 'pair', tuple(vals)


def review_decision(decision, iex, tiingo, sip, audit_at, other_advancing=None):
    """Exactly two predeclared label hypotheses and one 5s shadow latency.

    IEX positive-volume pair is unchanged control. Only a wholly available
    Tiingo price pair with explicit nonnegative volume may be a challenger
    when control missing; overlap price conflict vetoes. No after-cutoff
    price, missing/null volume, or mixed-source endpoint. A zero-volume bar
    is merely price-reference evidence, never proven trade or final bar.
    """
    d,a=map(timestamp,(decision,audit_at))
    if d.second or d.microsecond or d.minute%5 or a<d+5*S:
        raise ValueError('invalid audit window')
    if other_advancing is not None and (type(other_advancing) is not int or not 0<=other_advancing<=3):
        raise ValueError('invalid other-proxy support')
    cutoff=d+5*S
    base,bs,bp=_pair(iex,'iex',d,'open',cutoff)
    ref,rs,_=_pair(sip,'sip',d,'open',a,mature=True) if a>d+20*M else (None,'not_mature',(None,None))
    results={}
    for mode in LABELS:
        candidate,cs,cp=_pair(tiingo,'tiingo',d,mode,cutoff)
        conflict=any(x is not None and y is not None and abs(x-y)>TOL for x,y in zip(bp,cp))
        # Never override a valid control; only study replacement of missing,
        # not invalid, IEX evidence. Conflict means unknown.
        added=base is None and bs in ('missing','missing_endpoint','not_asof') and candidate is not None and not conflict
        chosen=base if base is not None else candidate if added else None
        def match(sign):
            return 'unknown' if sign is None or ref is None else 'agree' if sign==ref else 'disagree'
        def passes(sign, threshold):
            return None if sign is None or other_advancing is None else other_advancing+int(sign>0)>=threshold
        results[mode]={'control_status':bs,'tiingo_status':cs,'overlap_conflict':conflict,
           'new_direction':added,'control_reference':match(base),'challenger_reference':match(chosen),
           'new_direction_reference':match(candidate) if added else 'not_added',
           'reference_status':rs,
           'benchmark_vote_only':{str(k):{'control':passes(base,k),'challenger':passes(chosen,k),'reference':passes(ref,k),
               'new_false_pass': bool(added and passes(chosen,k) is True and passes(ref,k) is False),
               'new_pass_unknown_reference':bool(added and passes(chosen,k) is True and passes(ref,k) is None)}
               for k in (3,4)}}
    return dict(schema='bot2_dia_price_context_shadow_v1',decision=d.isoformat(),
            shadow_cutoff=cutoff.isoformat(),labels=results,price_finality_verified=False,
            raw_values_retained=False,execution_admitted=False,orders_submitted=0)


def retrospective_capacity(summary, frozen):
    """Authenticate archive externally. Counts only; no reconstructed as-of data.

    Full coverage of all expected minute prices mathematically supports all
    historical endpoint pairs. Partial margins cannot locate missing endpoints.
    """
    if (summary.get('schema')!=3 or summary.get('provider')!='Tiingo' or
        summary.get('status')!='completed_diagnostic' or not summary.get('protected_market_data_verified')
        or summary.get('raw_data_retained') is not False or summary.get('orders_submitted')!=0
        or summary.get('execution_eligible') is not False or summary.get('session_date')!=frozen['window']['date']):
        raise ValueError('wrong receipt')
    w=frozen['window']; o,c,e,a=map(timestamp,(w['open'],w['close'],w['entry_end'],summary['completed_bar_anchor']))
    if c-o!=390*M or not o<a<c or (a-o)%M or timestamp(frozen['frozen_at'])>=o:
        raise ValueError('wrong frozen window')
    n=(a-o)//M
    decisions=[o+i*5*M for i in range(5,79) if timestamp(w['entry_start'])<=o+i*5*M<e and o+i*5*M<=a]
    output={}
    for label in ('start_label','end_label'):
        b=summary['bars']['DIA']['hypotheses'][label]; p=b['valid_ohlc'];v=b['valid_positive_volume_ohlcv']
        if not all(type(z) is int for z in (p,v)) or not 0<=v<=p<=n or b['expected_completed']!=n or b['missing_prices_or_bars']!=n-p or b['missing_or_nonpositive_volume']!=p-v:
            raise ValueError('inconsistent price and volume counts')
        output[label]=dict(expected_minutes=n,price_minutes=p,strict_minutes=v,price_only_minutes=p-v,
          fully_covered_retrospective_dia_pairs=len(decisions) if p==n else None,
          exact_strict_dia_pairs=len(decisions) if v==n else 0 if v<2 else None,
          exact_live_asof_dia_pairs=None)
    return dict(schema='bot2_dia_price_context_capacity_v1',session=w['date'],entry_boundaries=len(decisions),
        label_hypotheses=output,provider_finality_unverified=True,not_independent_days=True,
        orders_submitted=0,execution_admitted=False)
