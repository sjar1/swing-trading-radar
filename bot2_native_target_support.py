"""Offline native-five-minute target support challenger, not a trading rule.

A complete native OHLCV prefix may support a separately specified five-minute
strategy. It cannot certify or reconstruct the original one-minute technicals.
No network, indicator/strategy changes, execution, or raw retention.
"""
from collections import Counter, defaultdict
from math import isfinite
from bot2_crossfeed_asof import _dt, _index, _at, M, MAX_OBSERVATIONS
from bot2_coherent_input_shadow import _quote_index, _quote
from bot2_native_context_rolling50 import (
    SOURCE, STEP, MIN_PEERS, native_decisions, _context, _shape, _price, _native_index, _native_at,
)
from bot2_ranked_data_challenger import freeze, digest
from bot2_moomoo_readonly import BENCHMARKS
from bot2_peer_breadth import counts, totals

VERSION = 'native_target_support_v1'
MIN_BLOCKS = 5
BLOCK_TYPES = {'agreement', 'native_only', 'conflict',
               'missing_native_complete_minute', 'missing_both'}


def archive_bound(quality, symbols):
    """Sharp retrospective count bounds from existing aggregate block counts.

    A missing native block can affect at most one additional symbol's complete
    prefix. No assumption of independence, or access to individual symbols.
    """
    n = quality['expected_five_minute_blocks']
    b = quality['blocks']
    if (type(symbols) is not int or not 1 <= symbols <= 500 or
            type(n) is not int or n % symbols or not 1 <= n // symbols <= 78 or
            not isinstance(b, dict) or set(b) - BLOCK_TYPES or
            any(type(v) is not int or v < 0 for v in b.values()) or sum(b.values()) != n):
        raise ValueError('invalid archive block accounting')
    blocks = n // symbols
    missing = b.get('missing_both', 0) + b.get('missing_native_complete_minute', 0)
    # A conflict is still a valid native OHLCV bar, not agreement with minutes.
    full22 = quality['recent']['full22']
    if type(full22) is not int or not 0 <= full22 <= symbols:
        raise ValueError('invalid minute support')
    return dict(symbols=symbols, blocks_per_symbol=blocks, valid_native=n-missing,
                expected_native=n, missing_native=missing,
                full_native_prefix_lower=max(0, symbols-missing),
                full_native_prefix_upper=symbols-(missing+blocks-1)//blocks,
                recent22_minute_count=full22, native_minute_conflicts=b.get('conflict', 0),
                retrospective_only=True, live_receipts_verified=False)


def _index_history(rows, names, opening, closing, audit):
    if not isinstance(rows, (list,tuple)) or len(rows) > 500*78*6:
        raise ValueError('bounded history required')
    idx = defaultdict(list)
    for r in rows:
        if (not isinstance(r,dict) or r.get('source') != SOURCE or
                r.get('symbol') not in names):
            raise ValueError('unexpected history source/roster')
        t, rev, rec = map(_dt,(r['label'],r['revision_at'],r['received_at']))
        if not opening <= t < closing or (t-opening)%STEP or not t<=rev<=rec<=audit:
            raise ValueError('invalid native history lineage')
        p,v=_price(r),r.get('v')
        if not (type(v) in (float,int) and isfinite(v) and v>0 and
                r.get('volume_unit')=='shares_per_5min'):
            v=None
        idx[r['symbol'],t].append((rev,rec,p,v))
    return idx


def _bar(idx, symbol, label, d):
    visible=[(rev,p,v) for rev,rec,p,v in idx.get((symbol,label),()) if rec<d]
    if not visible: return None
    latest=max(r for r,_,_ in visible)
    if latest<label+STEP: return None
    values={(p,v) for r,p,v in visible if r==latest}
    if len(values)!=1:return None
    p,v=next(iter(values))
    return (p,v) if p is not None and v is not None else None


def review(snapshot,published,prior,decision,selection_at,audit_at,context_receipts,
           history_receipts,minute_receipts,quotes):
    """Fixed rolling list chosen before detailed evidence, actual causal receipts.

    Compare native full-prefix support (>=5 full blocks, ending D-5m) with the
    original one-minute shape and unchanged 375-peer/four-benchmark/fresh-quote
    inputs on the same names. A missing archive is not a failed trade.
    """
    p=freeze(snapshot,published,prior)
    o,c,d,s,a=map(_dt,(p['opening'],p['closing'],decision,selection_at,audit_at))
    if d not in native_decisions(snapshot) or not d-5*M<s<d<=a<=c+24*60*M:
        raise ValueError('invalid decision/selection/audit')
    signs,_,_,_,selected,_,_=_context(p,o,c,d,s,s,context_receipts)
    ci=_native_index(context_receipts,set(p['ranked'])|set(BENCHMARKS),o,c,s)
    names=set(selected)
    h=_index_history(history_receipts,names,o,c,a) if history_receipts is not None else None
    if minute_receipts is not None and (not isinstance(minute_receipts,(list,tuple)) or
            len(minute_receipts)>MAX_OBSERVATIONS or any(not isinstance(r,dict) or
            r.get('source')!='iex' or r.get('symbol') not in names for r in minute_receipts)):
        raise ValueError('unexpected minute source/roster')
    m=_index(minute_receipts,names,o,c,a)[0] if minute_receipts is not None else None
    q=_quote_index(quotes,names,o,a) if quotes is not None else None
    n=int((d-STEP-o)//STEP)
    total=totals(p['ranked'],signs)
    bench=all(signs[x] is not None for x in BENCHMARKS)
    support=Counter()
    for name in selected:
        market=bench and signs[name] is not None and counts(p['ranked'],signs,name,total)[1]>=MIN_PEERS
        old=None if m is None else _shape([_at(m,'iex',name,o+j*M,'open',d)
                                          for j in range(int((d-M-o)//M))])
        bars=None if h is None else [_bar(h,name,o+j*STEP,d) for j in range(n)]
        new=None if bars is None else n>=MIN_BLOCKS and all(b is not None for b in bars)
        # The two native context endpoint closes must independently agree with
        # the later observed history; changed values are not silently blended.
        if new:
            context_idx=tuple(_native_at(ci,name,t,s)[1] for t in (d-25*M,d-10*M))
            closes=(bars[-4][0][3],bars[-1][0][3])
            if context_idx!=closes:
                new=False;support['endpoint_revision_conflicts']+=1
        fresh=None if q is None else _quote(q,name,d)=='fresh'
        support.update(old_shape=bool(old),native_shape=bool(new),fresh=bool(fresh),market=market,
                       old_joint=bool(old and fresh and market),native_joint=bool(new and fresh and market))
        if old is not None and new is not None and fresh and market:
            support.update(added=bool(new and not old),lost=bool(old and not new))
    return dict(version=VERSION,selected_count=len(selected),selected_sha256=digest(selected),
                expected_native_blocks=n,feature_age_seconds=300,
                original_shape=None if m is None else support['old_shape'],
                native_shape=None if h is None else support['native_shape'],
                fresh_quotes=None if q is None else support['fresh'],market_context=support['market'],
                original_joint=None if m is None or q is None else support['old_joint'],
                native_joint=None if h is None or q is None else support['native_joint'],
                added=None if m is None or h is None or q is None else support['added'],
                lost=None if m is None or h is None or q is None else support['lost'],
                endpoint_revision_conflicts=None if h is None else support['endpoint_revision_conflicts'],
                prior_rvol_verified=False,technical_signal_tested=False,execution_admitted=False,
                orders_submitted=0)

