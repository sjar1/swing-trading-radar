"""DIA benchmark-only quote clock, v1. Offline/shadow only; no network or orders.

IEX can publish current quotes when no price-eligible trade occurs in a minute.
Never synthesize OHLCV. One real, timely receipt at each planned boundary,
shared between the current and 15-min-earlier comparison, replaces the need
for DIA trade minutes in a DISTINCT context lane, not the fixed control.
"""
from collections import Counter
from datetime import timedelta
from math import isfinite
from bot2_data_confidence import timestamp, valid, at_decision, snapshot_id
from bot2_data_cohort import validate
import bot2_expansion as x

M=timedelta(minutes=1)
S=timedelta(seconds=1)
OTHERS=('SPY','QQQ','IWM')
VERSION='dia_quote_clock_v1'

def _number(n):
    return type(n) in (int,float) and isfinite(n) and n>0


def plan(snapshot):
    validate(snapshot)
    w=snapshot['window']; start,end,entry,close=map(timestamp,(w['open'],w['entry_end'],w['entry_start'],w['close']))
    if close-start!=390*M or timestamp(snapshot['frozen_at'])>=start:
        raise ValueError('regular pre-open frozen session required')
    d=start+25*M; decisions=[]
    while d<end:
        if d>=entry: decisions.append(d)
        d+=5*M
    return tuple(decisions),tuple(sorted({t for d in decisions for t in (d-15*M,d)}))


class QuoteClock:
    """No request loop; caller passes a trusted IEX data-only latest-quote receipt.

    One attempt per exact anchor, no replacing missing/invalid/late attempts.
    Prices live only in memory. Receipt and quote must BOTH precede anchor.
    A historical quote fetched later is deliberately not accepted.
    """
    def __init__(self,snapshot,*,diagnostic_decisions=None):
        self.decisions,self.anchors=plan(snapshot)
        self.diagnostic_only=diagnostic_decisions is not None
        if self.diagnostic_only:
            # Explicit fixed observation times within the regular session;
            # not strategy entry windows. Bounded to two pairs/four GETs.
            w=snapshot['window'];start,close=map(timestamp,(w['open'],w['close']))
            ds=tuple(map(timestamp,diagnostic_decisions))
            if not 1<=len(ds)<=2 or tuple(sorted(set(ds)))!=ds or any(
                not start+15*M<=d<close or (d-start)%(5*M) for d in ds):
                raise ValueError('invalid fixed diagnostic boundaries')
            self.decisions=ds;self.anchors=tuple(sorted({t for d in ds for t in (d-15*M,d)}))
        self.snapshot_id=snapshot_id(snapshot)
        self._receipts={}
        self._halted=False
    def record(self,anchor,receipt):
        t=timestamp(anchor)
        if t not in self.anchors or t in self._receipts:
            raise ValueError('unplanned or duplicate anchor')
        self._receipts[t]=('unavailable',None)
        if receipt is None:return 'unavailable'
        if (receipt.get('feed')!='iex' or receipt.get('symbol')!='DIA' or
            receipt.get('endpoint')!='/v2/stocks/quotes/latest'):
            raise ValueError('foreign source or delayed feed')
        try:
            req,rec=map(timestamp,(receipt['requested_at'],receipt['received_at']))
            q=receipt['quote'];qt=timestamp(q['t'])
            if not t-5*S<=req<=rec<t or not t-5*S<=qt<=rec:
                status='late_or_stale'
            elif not all(_number(q.get(k)) for k in ('bp','ap','bs','as')) or not q['bp']<q['ap']:
                status='invalid'
            elif q['ap']/q['bp']>1.002:
                status='wide'
            else:
                status='fresh'
                self._receipts[t]=(status,(q['bp'],q['ap']))
                return status
        except (KeyError,TypeError,ValueError,OverflowError):
            status='invalid'
        self._receipts[t]=(status,None)
        return status
    def capture_anchor(self,anchor,*,get,now):
        """One optional *injected* data-only GET, no credential retrieval/retry.
        Caller supplies an authorized transport and UTC clock; no default
        network client. This routine is not invoked by the fixed collector.
        Early invocation consumes nothing; missed time consumes the anchor
        without a request. Late response is discarded, not retried.
        """
        t=timestamp(anchor)
        if t not in self.anchors or t in self._receipts:
            raise ValueError('unplanned or duplicate anchor')
        if self._halted:
            self._receipts[t]=('not_requested_halted',None)
            return 'not_requested_halted'
        req=timestamp(now())
        if req<t-5*S:return 'not_due'
        if req>=t:
            self._receipts[t]=('missed_window',None)
            return 'missed_window'
        try:
            payload=get('/v2/stocks/quotes/latest?symbols=DIA&feed=iex')
            rec=timestamp(now())
            if not isinstance(payload,dict) or not isinstance(payload.get('quotes'),dict) or set(payload['quotes'])!={'DIA'}:
                self._receipts[t]=('unavailable',None)
                return 'unavailable'
            receipt={'symbol':'DIA','feed':'iex','endpoint':'/v2/stocks/quotes/latest',
                     'requested_at':req.isoformat(),'received_at':rec.isoformat(),
                     'quote':payload['quotes']['DIA']}
        except Exception as exc:  # no retry or token/raw/error output
            if getattr(exc,'code',None) in (401,403,429) or getattr(exc,'status_code',None) in (401,403,429):
                self._halted=True
                self._receipts[t]=('access_or_throttle_stop',None)
                return 'access_or_throttle_stop'
            self._receipts[t]=('unavailable',None)
            return 'unavailable'
        return self.record(t,receipt)

    def run_session(self,*,get,now,pause):
        """Single bounded observation worker (injected transport/clock only).
        At most one GET per planned endpoint, no per-boundary workflow launch.
        Run only with separately authorized live transport. If started after a
        boundary, record missed rather than backfill. Never sleep more than
        the fixed session interval and stop if clock fails to advance.
        """
        for t in self.anchors:
            if t in self._receipts:continue
            if self._halted:
                self._receipts[t]=('not_requested_halted',None)
                continue
            observed=timestamp(now())
            target=t-4*S
            if observed<target:
                delay=(target-observed).total_seconds()
                if delay>390*60:raise ValueError('too early for bounded session worker')
                pause(delay)
                after=timestamp(now())
                if after<target:raise ValueError('clock or wait did not advance to target')
            self.capture_anchor(t,get=get,now=now)
        return self.coverage()

    def coverage(self):
        statuses=Counter(v[0] for v in self._receipts.values())
        statuses['unobserved']=len(self.anchors)-len(self._receipts)
        pairs=Counter(self.pair(d)['status'] for d in self.decisions)
        return dict(planned_anchors=len(self.anchors),planned_decisions=len(self.decisions),
                    endpoint_status=dict(statuses),pair_status=dict(pairs),
                    raw_values_retained=False,orders_submitted=0)

    def pair(self,decision):
        d=timestamp(decision)
        if d not in self.decisions:raise ValueError('unplanned decision')
        a,b=(self._receipts.get(t,('unobserved',None)) for t in (d-15*M,d))
        if a[1] is None or b[1] is None:
            return {'status':'missing_pair','sign':None,'endpoint_status':[a[0],b[0]]}
        first,last=a[1],b[1]
        sign=1 if last[0]>first[1] else -1 if last[1]<first[0] else None
        return {'status':'separated' if sign is not None else 'overlap_unknown','sign':sign,
                'endpoint_status':['fresh','fresh']}


def _move(rows,first,last):
    a,b=rows.get(first),rows.get(last)
    return b['c']/a['c']-1 if valid(a) and valid(b) else None


def _patterns(bars,base,rv,votes):
    """Use original pattern function unchanged; never invent a DIA return."""
    return [x.setup(bars,dict(base,advancing=v),rv) for v in votes]


def shadow_boundary(snapshot,minute,native,clock,decision):
    """One exact aligned window. Return counts only, never an order or candidate.
    
    Original stock, watch, prior-volume, peer-count, SPY/IWM and pattern gates
    unchanged. Exact benchmark control preserved. Missing DIA can be recovered
    using a real quote band or, WITHOUT using a quote, only when both possible
    DIA vote completions lead to the SAME original setup. Quotes/stock execution
    are still unavailable in this result; never an admissible trade.
    """
    d=timestamp(decision)
    if clock.diagnostic_only or clock.snapshot_id!=snapshot_id(snapshot) or d not in clock.decisions or snapshot['feed']!='iex':
        raise ValueError('wrong frozen session, decision or feed')
    start=timestamp(snapshot['window']['open'])
    names=set(snapshot['volumes']); n=int((d-start)/M)
    if set(minute)!=names|set(x.r.PROXIES) or set(native)!=set(minute):
        raise ValueError('wrong population')
    # Disallow data after the decision; validate alignment via original gate.
    for rows,step in ((minute,M),(native,5*M)):
        if any(t<start or t+step>d or (t-start)%step for book in rows.values() for t in book):
            raise ValueError('non-as-of bar')
    # Malformed bars are never stock evidence. Original scanner drops them.
    minute={s:{t:b for t,b in rows.items() if valid(b)} for s,rows in minute.items()}
    native={s:{t:b for t,b in rows.items() if valid(b)} for s,rows in native.items()}
    audit=at_decision(snapshot,minute,native,{},d,'iex',d-M)
    data={s:minute[s] for s in names}
    watch=x.watchlist(data,start,snapshot['volumes'])
    counts=Counter()
    first,last=d-16*M,d-M
    moves={s:_move(minute[s],first,last) for s in x.r.PROXIES}
    quote=clock.pair(d)
    if any(audit['benchmark_missing'][s] for s in OTHERS):
        return dict(version=VERSION,decision=d.isoformat(),watch=len(watch),counts={'other_benchmark_missing':len(watch)},quote_status=quote['status'],orders_submitted=0,execution_admitted=False)
    ticks=[minute['SPY'][first+i*M]['c'] for i in range(16)]
    volatility=sum((b/a-1)**2 for a,b in zip(ticks,ticks[1:]))**.5
    stock_moves={s:_move(data[s],first,last) for s in names}
    for s in watch:
        row=audit['rows'][s];counts['watch_checked']+=1
        # Keep all original diagnostic data vetoes except DIA's own gap.
        if set(row['reasons'])-{'benchmark_gap','quote_not_sampled'}:
            counts['other_data_veto']+=1;continue
        rv=x.ratio(data[s],start,n,snapshot['volumes'][s])
        bars=[data[s][start+i*M] for i in range(n) if start+i*M in data[s]]
        if (rv is None or rv<1.25 or len(bars)<.8*n or not 10<=bars[-1]['c']<=150 or
            sum(start+i*M in data[s] for i in range(15))<12 or
            not all(d-i*M in data[s] for i in range(1,23))):
            counts['original_stock_veto']+=1;continue
        peers=[v for name,v in stock_moves.items() if name!=s and v is not None]
        if len(peers)<max(5,.75*(len(names)-1)):
            counts['other_data_veto']+=1;continue
        if stock_moves[s] is None:
            counts['other_data_veto']+=1;continue
        base={'returns':{k:moves[k] for k in OTHERS},'breadth':sum(v>0 for v in peers)/len(peers),
              'relative':stock_moves[s]-moves['IWM'],'volatility':volatility}
        core=sum(moves[k]>0 for k in OTHERS)
        if moves['DIA'] is not None:
            counts['exact_DIA_stock_checks']+=1
            if _patterns(bars,base,rv,[core+int(moves['DIA']>0)])[0]:
                counts['exact_control_prequote']+=1
            continue
        counts['DIA_only_remaining_checks']+=1
        possibilities=_patterns(bars,base,rv,[core,core+1])
        if possibilities[0] is not None and possibilities[0]==possibilities[1]:
            counts['invariant_prequote']+=1
        elif possibilities[0]!=possibilities[1]:
            counts['DIA_vote_changes_pattern']+=1
            if quote['sign'] is not None and possibilities[int(quote['sign']>0)] is not None:
                counts['quote_resolved_prequote']+=1
        else:counts['both_vote_completions_reject']+=1
    return dict(version=VERSION,decision=d.isoformat(),watch=len(watch),counts=dict(counts),
                quote_status=quote['status'],orders_submitted=0,execution_admitted=False)


def archive_ceiling(report):
    """Read already-published aggregate, no raw reconstruction. Exact strict
    prequote COUNTERFACTUAL counts under optimistic removal of named gaps.
    A consultation of full benchmark repairs is an upper bound on DIA repairs.
    Historical quote observations are not a live receipt or a trade."""
    from bot2_entry_window_review import validate as verify
    if (report.get('mode')!='PAPER_DRY_RUN' or report.get('orders_submitted')!=0 or
        report.get('raw_retention')!='temporary_runner_only'):
        raise ValueError('non-research archive')
    a=verify(report,'iex')
    if a is None:raise ValueError('missing audited IEX input')
    result={}
    for group,g in a['groups'].items():
        masks=g.get('missing_input_patterns')
        if not isinstance(masks,dict):raise ValueError('no exact joint masks')
        def ceiling(*removals):
            return sum(n for k,n in masks.items() if k=='-' or set(k.split('|'))<=set(removals))
        result[group]=dict(slots=g['slots'],control=ceiling(),
             all_benchmark_repaired=ceiling('benchmark_gap'),
             all_peer_repaired=ceiling('peer_coverage'),
             all_benchmark_and_peer_repaired=ceiling('benchmark_gap','peer_coverage'),
             all_benchmark_peer_and_stock_minute_repaired=ceiling('benchmark_gap','peer_coverage','minute_gap'))
    q=report['dia_recovery_paths']['data']; hist=q['quote_comparison']['iex_pair_missing']
    if (q['through']!=report['through'] or q['feed']!='iex' or q['eligible_decisions']!=a['entry_decisions'] or
        report['dia_recovery_paths']['status']!='ok' or q['sampled_decisions']>q['eligible_decisions']):
        raise ValueError('wrong DIA diagnostic scope')
    k={f:hist.get(f,0) for f in ('sampled','quote_pair_fresh','sip_sign_agree','sip_sign_disagree','sip_sign_unknown','dia_only_context_headroom')}
    if not all(type(v) is int and v>=0 for v in k.values()) or not (k['quote_pair_fresh']<=k['sampled']<=q['sampled_decisions'] and
        k['sip_sign_agree']+k['sip_sign_disagree']+k['sip_sign_unknown']==k['quote_pair_fresh'] and k['dia_only_context_headroom']<=k['quote_pair_fresh']):
        raise ValueError('inconsistent historical quote counts')
    # Separately predeclared broad quote samples may overlap midpoint samples:
    # report them separately, never add them or extrapolate to all boundaries.
    section=report.get('peer_quote_recovery',{})
    band=None
    if section.get('status')=='ok':
        payload=section['data']; raw=payload['evaluation']['dia_joint_context']
        size=payload['capture']['sampled_boundaries']
        keys=('original_benchmark_complete','only_dia_missing','other_proxy_missing','fresh_quote_pair','band_direction','band_reference_agree','band_reference_disagree','band_reference_unknown')
        band={f:raw.get(f,0) for f in keys}
        if (type(size) is not int or not 0<=size<=a['entry_decisions'] or
            any(type(v) is not int or v<0 for v in band.values()) or
            sum(band[f] for f in keys[:3])!=size or not
            0<=band['band_direction']<=band['fresh_quote_pair']<=band['only_dia_missing'] or
            sum(band[f] for f in keys[-3:])!=band['band_direction']):
            raise ValueError('inconsistent historical band counts')
        band['sampled_boundaries']=size
    return dict(session=report['session'],status=report['status'],decisions=a['entry_decisions'],
                benchmark_windows=a['benchmark_windows'],groups=result,historical_midpoint_missing_DIA=k,
                historical_nonoverlap_quote_sample=band,
                actual_live_pairs=None,trade_outcomes=None,orders_submitted=0)
