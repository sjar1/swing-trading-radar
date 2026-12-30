"""Prior-only 26-stock, fixed one-completed-minute watermark research.

Observation at a boundary cannot include a genuinely completed bar ending
at that same instant if receipt must strictly precede it. Compare a fixed
one-minute-earlier feature watermark to predeclared 0/2/5-second delays.
Use complete single-source OHLCV only, no mixed or invented volume, and
no execution admission. This is a distinct diagnostic, not a core rule.
"""
from collections import Counter
from datetime import timedelta
from bot2_crossfeed_asof import _dt,_index,_at,M
from bot2_data_cohort import rank
from bot2_data_confidence import snapshot_id
from bot2_dia_quote_clock import plan

VERSION='target_fixed_watermark_v1'
MODES=(('iex','open'),('moomoo_cur_kline','open'),('moomoo_cur_kline','close'))
CLOCKS=(('exact_0s',0,0),('exact_2s',2,0),('exact_5s',5,0),('closed_minute_watermark',0,1))

def _support(rows):
    valid=[r[1] is not None and r[2] is not None for r in rows]
    n=len(rows);count=sum(valid)
    recent=n>=22 and all(valid[-22:])
    opening=n>=15 and sum(valid[:15])>=12
    return dict(priced_volume_minutes=count,expected_minutes=n,
                recent22_complete=recent,opening12_of15=opening,
                eighty_percent=5*count>=4*n,full_session_to_watermark=all(valid),
                original_shape_inputs=recent and opening and 5*count>=4*n)

def review(snapshot,records,decision,audit_at,*,quote_clock=None):
    """Only prior-frozen cohort. Compare fixed windows, no label/arm selection.

    Moomoo receipts must come from current-K-line (not push/RT). Input
    adapter has to authenticate source/timestamp semantics; open/close
    hypotheses remain independently reported. No actual same-source
    historical RVOL or price pattern, fill, order or P&L is inferred.
    """
    decisions,_=plan(snapshot);d,a=map(_dt,(decision,audit_at))
    if d not in decisions:raise ValueError('foreign fixed decision')
    o,close=map(_dt,(snapshot['window']['open'],snapshot['window']['close']))
    names=tuple(rank(snapshot))
    if len(names)!=26:raise ValueError('exact prior cohort required')
    if not d<=a<=close+timedelta(days=1) or not isinstance(records,(list,tuple)) or len(records)>26*390*12:
        raise ValueError('unbounded audit')
    if any(not isinstance(r,dict) or r.get('source') not in ('iex','moomoo_cur_kline') or
            r.get('symbol') not in names for r in records):
        raise ValueError('foreign source or cohort')
    if quote_clock is not None and (quote_clock.snapshot_id!=snapshot_id(snapshot) or d not in quote_clock.decisions):
        raise ValueError('foreign quote clock')
    # Current K-line adapter alias scoped only to common validated receipt
    # index. No push, delayed SIP or alternative label is promoted.
    indexed=[dict(r,source='moomoo_kline') if r['source']=='moomoo_cur_kline' else r for r in records]
    idx,timing=_index(indexed,set(names),o,close,a)
    result={}
    for label,seconds,back in CLOCKS:
        cutoff=d+timedelta(seconds=seconds);end=d-back*M
        if cutoff>min(a,close):
            result[label]={'status':'cutoff_unavailable'};continue
        n=int((end-o)//M);summaries={};groups={}
        for src,mode in MODES:
            key=src+'/'+mode;internal='moomoo_kline' if src=='moomoo_cur_kline' else src
            counts=Counter();last=Counter();eligible=set()
            for s in names:
                rows=[_at(idx,internal,s,o+j*M,mode,cutoff) for j in range(n)]
                v=_support(rows);counts.update(v)
                last[rows[-1][0]]+=1
                if v['original_shape_inputs']:eligible.add(s)
            groups[key]=eligible
            # We deliberately do not use a quote from d as an execution quote
            # for d+2/5. For methods at d, record independently proven quote
            # availability as extra, never trade eligibility.
            timed_quote_count=sum(quote_clock.band(d,s) is not None for s in eligible) if quote_clock is not None and seconds==0 else None
            summaries[key]=dict(symbols=26,input_counts=dict(counts),last_bar_status=dict(last),
                source_consistent_with_fresh_context_quote=timed_quote_count)
        iex=groups['iex/open'];deltas={}
        for key in ('moomoo_cur_kline/open','moomoo_cur_kline/close'):
            mm=groups[key]
            deltas[key]=dict(both_complete=len(iex&mm),iex_only=len(iex-mm),moomoo_only=len(mm-iex),
                neither_complete=26-len(iex|mm))
        result[label]=dict(status='diagnostic',cutoff=cutoff.isoformat(),feature_end=end.isoformat(),
            feature_age_seconds=int((cutoff-end).total_seconds()),single_source=summaries,matched_lanes=deltas)
    # Compare lagged watermark to the same source at exact d, not an
    # after-outcome source switch or a per-symbol label optimization.
    gain={}
    if result.get('exact_0s',{}).get('status')==result.get('closed_minute_watermark',{}).get('status')=='diagnostic':
        for k in result['exact_0s']['single_source']:
            base=result['exact_0s']['single_source'][k]['input_counts']['original_shape_inputs']
            later=result['closed_minute_watermark']['single_source'][k]['input_counts']['original_shape_inputs']
            gain[k]=later-base
    return dict(version=VERSION,session=snapshot['window']['date'],decision=d.isoformat(),audit_at=a.isoformat(),
        frozen_digest=snapshot_id(snapshot),timing=timing,observations=result,watermark_net_input_count=gain,
        label_semantics_verified=False,prior_RVOL_verified=False,price_or_volume_sources_combined=False,
        execution_admitted=False,orders_submitted=0)
