"""Bounded same-feed single-symbol retry, diagnostic only.

Never substitute SIP for IEX, forward-fill or override provider observations.
Raw retry rows stay in memory; only aggregate counters leave the runner.
"""
from collections import Counter
from math import ceil
import time
from urllib.parse import urlencode
import bot2_expansion as x

M=x.M
P=tuple(x.r.PROXIES)
MAX_PER_EQUITY_GROUP=3
MAX_REQUESTS=len(P)+2*MAX_PER_EQUITY_GROUP
WALL_BUDGET_SECONDS=35
FIELDS=('o','h','l','c','v')


def direct_minute(start,cutoff,feed,symbols):
    if feed not in ('iex','sip') or len(symbols)!=1:
        raise ValueError('Expected one same-feed symbol')
    symbol=symbols[0]
    params=dict(symbols=symbol,timeframe='1Min',start=start.isoformat(),
                end=cutoff.isoformat(),feed=feed,adjustment='raw',limit=10000)
    # The basic GET guard is installed by capture(). No retry/backoff or
    # pagination: at most 390 bars fit the single response.
    time.sleep(.55)
    payload=x.r.api(x.e.DATA,'/v2/stocks/bars?'+urlencode(params))
    if payload.get('next_page_token') or 'bars' not in payload:
        raise ValueError('Truncated single-symbol response')
    grouped=payload['bars'] or {}
    if not isinstance(grouped,dict) or set(grouped)-{symbol}:
        raise ValueError('Unexpected single-symbol response')
    rows={}
    for b in grouped.get(symbol,[]):
        t=x.parse(b['t']).astimezone(x.e.NY)
        if not start<=t<=cutoff or (t-start)%M or t in rows:
            raise ValueError('Invalid single-symbol timestamp')
        rows[t]=b
    return {symbol:rows}


def retry(names,cohort,minute,start,cutoff,feed,get=None,clock=time.monotonic):
    if (feed not in ('iex','sip') or len(set(names))!=len(names)
            or len(set(cohort))!=len(cohort) or not set(cohort)<=set(names)
            or set(names)&set(P) or set(minute)!=set(names)|set(P)
            or start>cutoff or (cutoff-start)%M or cutoff-start>=390*M):
        raise ValueError('Invalid retry population or window')
    if get is None:get=direct_minute
    expected={start+i*M for i in range(int((cutoff-start)/M)+1)}
    for rows in minute.values():
        if not set(rows)<=expected:raise ValueError('Unaligned original bars')
    def gaps(s):
        return sum(t not in minute[s] or not x.valid(minute[s][t]) for t in expected)
    def selected(group):
        return sorted((s for s in group if gaps(s)),key=lambda s:(-gaps(s),s))[:MAX_PER_EQUITY_GROUP]
    labels={'benchmarks':[s for s in P if gaps(s)],
            'quality_cohort':selected(cohort),
            'other_universe':selected(set(names)-set(cohort))}
    labels['benchmarks'].sort(key=lambda s:(s!='DIA',s))
    start_clock=clock();results={};benchmarks={};requests=0
    for label,symbols in labels.items():
        counters=Counter();statuses=Counter()
        for s in symbols:
            original=minute[s]; before=gaps(s)
            counters['selected_original_missing_or_invalid']+=before
            if clock()-start_clock>=WALL_BUDGET_SECONDS:
                statuses['budget_skipped']+=1;continue
            requests+=1
            try:
                response=get(start,cutoff,feed,[s])
                if set(response)!={s} or not set(response[s])<=expected:
                    raise ValueError('Invalid retry response population')
                rows=response[s]
                count=Counter()
                for stamp in expected:
                    a,b=original.get(stamp),rows.get(stamp)
                    av=a is not None and x.valid(a);bv=b is not None and x.valid(b)
                    if not av and bv:count['valid_retry_for_gap']+=1
                    elif av and not bv:count['lost_valid']+=1
                    elif av and bv:
                        count['identical_valid' if all(a[k]==b[k] for k in FIELDS) else 'revised_valid']+=1
                    else:count['still_missing_or_invalid']+=1
                    if b is not None and not bv:count['invalid_retry']+=1
                # A repaired union remains a late diagnostic; never feed it to a strategy.
                usable=not (count['revised_valid'] or count['lost_valid'] or count['invalid_retry'])
                count['consistent_late_recovery']=count['valid_retry_for_gap'] if usable else 0
                if s in P:
                    endpoints={cutoff-i*M for i in (range(16) if s=='SPY' else (0,15))}
                    absent={t for t in endpoints if t not in original or not x.valid(original[t])}
                    count['required_endpoint_gaps']=len(absent)
                    count['consistent_endpoint_recovery']=sum(t in rows and x.valid(rows[t]) for t in absent) if usable else 0
                    benchmarks[s]=dict(status='ok',expected=len(expected),original_valid=len(expected)-before,
                                       **dict(count))
                counters.update(count);statuses['ok']+=1
            except Exception as exc:
                statuses['request_unavailable']+=1
                if s in P:benchmarks[s]=dict(status='unavailable',reason=type(exc).__name__,
                                            expected=len(expected),original_valid=len(expected)-before)
        results[label]=dict(selected=len(symbols),statuses=dict(statuses),counts=dict(counters))
    for s in P:
        if s not in benchmarks:
            benchmarks[s]=dict(status='not_needed' if not gaps(s) else 'budget_skipped',
                               expected=len(expected),original_valid=len(expected)-gaps(s))
    return dict(feed=feed,through=cutoff.isoformat(),request_cap=MAX_REQUESTS,requests=requests,
                wall_start_budget_seconds=WALL_BUDGET_SECONDS,groups=results,benchmarks=benchmarks,
                interpretation='Late same-feed diagnostic only; no price imputation, execution-time receipt or strategy changes.' )

# Distinct DIA-only diagnostic paths. Provider rules: Alpaca Market Data FAQ,
# https://docs.alpaca.markets/us/docs/market-data-faq#how-are-bars-aggregated
# Known minute-price updating conditions (tapes A/B/C). No reconstruction.
DIA_REQUEST_CAP=20  # 1 single-symbol bars, <=3 trade pages, <=16 quote windows
DIA_WALL_START_SECONDS=65
DIA_QUOTE_BOUNDARIES=8
DIA_TRADE_PAGES=3
DIA_PRICE_OK={'A':set(' EFKLOTX56'),'B':set(' EFKLOTX56'),'C':set('@ABDFKLOTXY56')}
DIA_PRICE_EXCLUDED={'A':set('BCHIMNPQRUVZ479'),'B':set('BCHIMNPQRUVZ479'),'C':set('CGHIMNPQRUVWZ479')}


def dia_trade_class(trade):
    """Conservative documented condition classification, not reconstructed OHLCV."""
    tape=trade.get('z');conditions=trade.get('c')
    if tape not in DIA_PRICE_OK or not isinstance(conditions,list) or not conditions:
        return 'condition_unknown'
    if any(type(c) is not str or len(c)!=1 for c in conditions):
        return 'condition_unknown'
    if any(c in DIA_PRICE_EXCLUDED[tape] for c in conditions):return 'price_excluded'
    if all(c in DIA_PRICE_OK[tape] for c in conditions):return 'price_updating'
    return 'condition_unknown'


def dia_compare_bars(original,rows,start,cutoff):
    """Check another official endpoint without replacing a captured bar."""
    expected={start+i*M for i in range((cutoff-start)//M+1)}
    if not set(original)<=expected or not set(rows)<=expected:raise ValueError('Invalid DIA bar window')
    counts=Counter()
    for stamp in expected:
        a,b=original.get(stamp),rows.get(stamp)
        av=x.valid(a) if a is not None else False; bv=x.valid(b) if b is not None else False
        if bv and av:counts['identical_valid' if all(a[k]==b[k] for k in FIELDS) else 'revised_valid']+=1
        elif av:counts['lost_valid']+=1
        elif bv:counts['valid_alternate_for_gap']+=1
        else:counts['still_missing_or_invalid']+=1
        if b is not None and not bv:counts['invalid_alternate']+=1
    consistent=not any(counts[k] for k in ('revised_valid','lost_valid','invalid_alternate'))
    return dict(expected=len(expected),counts=dict(counts),
                consistent_recovery=counts['valid_alternate_for_gap'] if consistent else 0)


def dia_trade_census(payloads,original,start,cutoff):
    """A complete fixed-window trade census only. Any invalid/truncated data abstains."""
    expected={start+i*M for i in range((cutoff-start)//M+1)}
    if not set(original)<=expected:raise ValueError('Invalid DIA original window')
    buckets={t:Counter() for t in expected};prev=None;seen=set();total=0
    for trade in payloads:
        stamp=x.parse(trade['t'])
        if stamp.utcoffset() is None or not start<=stamp<=cutoff+M or (prev is not None and stamp<prev):
            raise ValueError('Invalid DIA trade chronology')
        prev=stamp
        if stamp==cutoff+M:continue  # inclusive API end, exclusive minute interval
        if not all(type(trade.get(k)) in (int,float) and 0<trade[k]<float('inf') for k in ('p','s')):
            raise ValueError('Invalid DIA trade')
        ident=(trade.get('x'),trade.get('i'),stamp.date())
        if ident[0] is None or ident[1] is None or ident in seen:raise ValueError('Missing or duplicate trade identity')
        seen.add(ident);total+=1
        bucket=start+((stamp-start)//M)*M
        buckets[bucket][dia_trade_class(trade)]+=1
    counts=Counter();present=Counter();conditions=Counter()
    for t,c in buckets.items():
        conditions.update(c)
        status=('no_reported_trade' if not c else 'known_price_updating_trade' if c['price_updating'] else
                'condition_unknown' if c['condition_unknown'] else 'only_price_excluded_trades')
        (present if t in original and x.valid(original[t]) else counts)[status]+=1
    return dict(expected=len(expected),trades=total,trade_conditions=dict(conditions),
                missing_bar_minutes=dict(counts),valid_bar_minutes=dict(present))


def quote_band(rows,stamp):
    """Latest valid bid/ask strictly before endpoint; never skip invalid newest."""
    if not isinstance(rows,list):raise ValueError('Invalid quote list')
    latest=None;latest_time=None;ambiguous=False;previous=None
    for q in rows:
        t=x.parse(q['t'])
        if t.utcoffset() is None or not stamp-5*M/60<=t<=stamp or (previous is not None and t<previous):
            raise ValueError('Invalid quote window/order')
        previous=t
        if t==stamp:continue
        if t==latest_time:
            if any(q.get(k)!=latest.get(k) for k in ('bp','ap','bs','as')):ambiguous=True
        else:latest=q;latest_time=t;ambiguous=False
    if latest is None:return None,'no_prior_quote'
    if ambiguous:return None,'ambiguous_latest_quote'
    if not all(type(latest.get(k)) in (float,int) and 0<latest[k]<float('inf') for k in ('bp','ap','bs','as')):
        return None,'invalid_quote'
    bid,ask=latest['bp'],latest['ap']
    if not bid<ask:return None,'invalid_quote'
    if ask/bid>1.002:return None,'wide_quote'
    return (bid,ask),'fresh'


def dia_quote_mid(rows,stamp):
    band,status=quote_band(rows,stamp)
    return ((band[0]+band[1])/2 if band is not None else None),status


def decision_times(frozen,cutoff):
    w=frozen['window'];start=x.parse(w['open']);entry_start=x.parse(w['entry_start']);end=x.parse(w['entry_end'])
    if not start<=cutoff<x.parse(w['close']) or (cutoff-start)%M:raise ValueError('Invalid DIA cutoff')
    candidates=[];t=start+25*M
    while t<end and t-M<=cutoff:
        if t>=entry_start:candidates.append(t)
        t+=5*M
    return candidates


def dia_quote_plan(frozen,cutoff):
    candidates=decision_times(frozen,cutoff)
    n=len(candidates);k=min(n,DIA_QUOTE_BOUNDARIES)
    # Equally spaced chronological selection, independent of coverage/sign/outcomes.
    picked=[candidates[i*(n-1)//(k-1)] for i in range(k)] if k>1 else candidates
    return n,picked


# Broad-market diagnostic: independent from the single-DIA quota and from
# the unchanged trading/strategy quote planner. No paid or alternate feed.
PEER_QUOTE_BOUNDARIES=3
PEER_QUOTE_BATCH_SIZE=100
PEER_QUOTE_REQUEST_CAP=48
PEER_QUOTE_WALL_SECONDS=100
PEER_QUOTE_PAGES_PER_BATCH=3
PEER_QUOTE_PACE=.75


def peer_quote_plan(frozen,cutoff):
    """Fixed time-only first/middle/last samples; no outcome-based selection."""
    candidates=decision_times(frozen,cutoff)
    n=len(candidates);k=min(n,PEER_QUOTE_BOUNDARIES)
    decisions=[candidates[i*(n-1)//(k-1)] for i in range(k)] if k>1 else candidates
    names=sorted(set(frozen['volumes'])|{'DIA'})
    if len(names)!=len(frozen['volumes'])+1 or not 301<=len(names)<=501:
        raise ValueError('Unexpected frozen peer population')
    # Balanced batches, at most 100 symbols, including DIA once per endpoint.
    step=ceil(len(names)/ceil(len(names)/PEER_QUOTE_BATCH_SIZE))
    batches=[tuple(names[i:i+step]) for i in range(0,len(names),step)]
    stamps=sorted({t for d in decisions for t in (d-15*M,d)})
    return n,decisions,stamps,batches


def peer_quote_capture(frozen,cutoff,get,*,clock=time.monotonic,pause=time.sleep,
                       max_requests=PEER_QUOTE_REQUEST_CAP,wall_seconds=PEER_QUOTE_WALL_SECONDS):
    """Read bounded multi-symbol IEX quote windows; raw bands stay in memory.

    A batch is accepted only after its full pagination chain completes. No
    inferred absent symbol from truncated pages, no retry, and no use of a
    later/invalid quote. Every planned symbol-endpoint has an explicit status.
    Returns aggregate meta plus private in-memory bands/status sidecars.
    """
    if (type(max_requests) is not int or not 0<=max_requests<=PEER_QUOTE_REQUEST_CAP or
            not 0<=wall_seconds<=PEER_QUOTE_WALL_SECONDS):raise ValueError('Invalid peer quote budget')
    n,decisions,stamps,batches=peer_quote_plan(frozen,cutoff)
    names=[s for batch in batches for s in batch]
    states={t:{s:'not_requested' for s in names} for t in stamps};bands={t:{} for t in stamps}
    began=clock();requests=0;stop=None;complete_batches=0;outcomes=Counter()
    for stamp in stamps:
        for symbols in batches:
            if stop:continue
            params=dict(symbols=','.join(symbols),start=(stamp-5*M/60).isoformat(),
                         end=stamp.isoformat(),feed='iex',sort='asc',limit=10000,asof='-')
            rows={s:[] for s in symbols};tokens=set();status='incomplete_batch';attempted=False
            try:
                for _ in range(PEER_QUOTE_PAGES_PER_BATCH):
                    if requests>=max_requests:stop='request_cap';break
                    # Existing authenticated GET timeout is 15 seconds. Allow
                    # that entire period plus pacing within the wall budget.
                    if clock()-began+15+PEER_QUOTE_PACE>wall_seconds:stop='time_cap';break
                    requests+=1;attempted=True;pause(PEER_QUOTE_PACE)
                    payload=get('/v2/stocks/quotes?'+urlencode(params))
                    if (not isinstance(payload,dict) or 'quotes' not in payload or
                            'next_page_token' not in payload):raise ValueError('Incomplete quote payload')
                    group=payload['quotes']
                    if group is None:group={}
                    if (not isinstance(group,dict) or set(group)-set(symbols) or
                            any(not isinstance(v,list) for v in group.values()) or
                            sum(map(len,group.values()))>10000):raise ValueError('Foreign or malformed quote payload')
                    for s,values in group.items():rows[s].extend(values)
                    token=payload['next_page_token']
                    if token is None or token=='':
                        # Validate ALL rows even if some symbols have no quote.
                        checked={s:quote_band(v,stamp) for s,v in rows.items()}
                        for s,(band,state) in checked.items():
                            states[stamp][s]=state
                            if band is not None:bands[stamp][s]=band
                        status='complete';complete_batches+=1;break
                    if not isinstance(token,str) or len(token)>4096 or token in tokens:
                        raise ValueError('Invalid quote pagination token')
                    tokens.add(token);params['page_token']=token
            except Exception as exc:
                status='request_error';stop='provider_http_error' if getattr(exc,'code',None) else 'provider_or_validation_error'
            if status!='complete' and attempted:
                for s in symbols:states[stamp][s]=status
            if attempted:outcomes[status]+=1
    # Do not publish raw messages, names, price bands, request URLs or tokens.
    counts=Counter(state for row in states.values() for state in row.values());expected=len(names)*len(stamps)
    if sum(counts.values())!=expected:raise ValueError('Peer quote denominator mismatch')
    capture_status='empty_plan' if not stamps else 'complete' if complete_batches==len(stamps)*len(batches) else 'partial' if complete_batches else 'unavailable'
    return dict(status=capture_status,eligible_boundaries=n,sampled_boundaries=len(decisions),sampled_times=[t.isoformat() for t in decisions],unique_endpoints=len(stamps),
                symbols_including_dia=len(names),expected_symbol_endpoints=expected,planned_batches=len(stamps)*len(batches),
                complete_batches=complete_batches,requests=requests,request_cap=max_requests,wall_budget_seconds=wall_seconds,
                per_batch_page_cap=PEER_QUOTE_PAGES_PER_BATCH,batch_outcomes=dict(outcomes),endpoint_status=dict(counts),stop=stop),decisions,bands,states


def dia_sign(rows,decision):
    a,b=(rows.get(t) for t in (decision-16*M,decision-M))
    return ((b['c']>a['c'])-(b['c']<a['c']) if a is not None and b is not None and x.valid(a) and x.valid(b) else None)


def dia_quote_comparison(decisions,mids,iex,sip):
    """Same-time direction shadow, not a bar fill or strategy promotion."""
    counts={label:Counter() for label in ('iex_pair_present','iex_pair_missing')}
    for decision in decisions:
        original=dia_sign(iex['DIA'],decision);ref=dia_sign(sip['DIA'],decision) if sip is not None else None
        a,b=(mids.get(t) for t in (decision-15*M,decision));c=counts['iex_pair_present' if original is not None else 'iex_pair_missing']
        c['sampled']+=1
        if a is None or b is None:c['quote_pair_unavailable']+=1;continue
        sign=(b>a)-(b<a);c['quote_pair_fresh']+=1
        if original is not None:c['iex_sign_agree' if sign==original else 'iex_sign_disagree']+=1
        if ref is None:c['sip_sign_unknown']+=1
        else:c['sip_sign_agree' if sign==ref else 'sip_sign_disagree']+=1
        # Does a complete, separately measured quote pair isolate the DIA gap?
        other=all(dia_sign(iex[s],decision) is not None for s in ('SPY','QQQ','IWM')) and all(
            t in iex['SPY'] and x.valid(iex['SPY'][t]) for t in (decision-i*M for i in range(1,17)))
        if original is None and other:c['dia_only_context_headroom']+=1
    return {k:dict(v) for k,v in counts.items()}


def dia_paths(frozen,iex,sip,cutoff,get=None,clock=time.monotonic):
    """Independent bounded GET diagnostic while original matched rows are in memory.

    No raw output and no mutation of either feed. API errors, partial trade
    pages, unavailable quotes and timing limits never count as data recovered.
    """
    start=x.parse(frozen['window']['open']);n,decisions=dia_quote_plan(frozen,cutoff)
    original=iex['DIA'];began=clock();requests=0;stopped=False
    if get is None:
        def get(path):
            time.sleep(.55)
            return x.r.api(x.e.DATA,path)
    def request(route,params):
        nonlocal requests,stopped
        if stopped or requests>=DIA_REQUEST_CAP or clock()-began>=DIA_WALL_START_SECONDS:
            raise TimeoutError('DIA diagnostic budget')
        requests+=1
        try:return get(route+'?'+urlencode(params))
        except Exception as exc:
            if getattr(exc,'code',None) in (401,403,429):stopped=True
            raise
    common=dict(start=start.isoformat(),end=cutoff.isoformat(),feed='iex',timeframe='1Min',adjustment='raw',limit=10000)
    # A genuinely distinct endpoint from prior multi-symbol endpoint retries.
    try:
        p=request('/v2/stocks/DIA/bars',common)
        if p.get('symbol')!='DIA' or p.get('next_page_token') or not isinstance(p.get('bars'),list):
            raise ValueError('Invalid or incomplete alternate bar payload')
        rows={}
        for b in p['bars']:
            t=x.parse(b['t'])
            if t in rows:raise ValueError('Duplicate DIA bar')
            rows[t]=b
        bars=dict(status='ok',**dia_compare_bars(original,rows,start,cutoff))
    except Exception as exc:bars=dict(status='unavailable',reason=type(exc).__name__)
    # Full-window IEX trade census, unlike the prior newest-gap single sample.
    pages=0
    try:
        params=dict(symbols='DIA',start=start.isoformat(),end=(cutoff+M).isoformat(),feed='iex',limit=10000,sort='asc')
        trades=[];tokens=set()
        while pages<DIA_TRADE_PAGES:
            p=request('/v2/stocks/trades',params);pages+=1
            if 'trades' not in p:raise ValueError('Missing trades field')
            g=p['trades']
            if g is None:g={}
            if not isinstance(g,dict) or set(g)-{'DIA'} or not isinstance(g.get('DIA',[]),list):
                raise ValueError('Invalid trade payload')
            trades.extend(g.get('DIA',[]));token=p.get('next_page_token')
            if not token:break
            if not isinstance(token,str) or token in tokens:raise ValueError('Invalid trade pagination')
            tokens.add(token);params['page_token']=token
        if token:raise ValueError('Incomplete bounded trade census')
        census=dict(status='ok',pages=pages,**dia_trade_census(trades,original,start,cutoff))
    except Exception as exc:census=dict(status='unavailable',pages=pages,reason=type(exc).__name__)
    mids={};quote_status=Counter();keys=sorted({t for d in decisions for t in (d-15*M,d)})
    for stamp in keys:
        try:
            p=request('/v2/stocks/DIA/quotes',dict(start=(stamp-5*M/60).isoformat(),end=stamp.isoformat(),feed='iex',limit=10000,sort='asc'))
            if p.get('symbol')!='DIA' or p.get('next_page_token') or not isinstance(p.get('quotes'),list):
                raise ValueError('Invalid or incomplete quote payload')
            m,status=dia_quote_mid(p['quotes'],stamp);mids[stamp]=m;quote_status[status]+=1
        except Exception as exc:quote_status['unavailable_'+type(exc).__name__]+=1
    return dict(version=1,feed='iex',status='diagnostic',through=cutoff.isoformat(),
                request_cap=DIA_REQUEST_CAP,requests=requests,wall_start_budget_seconds=DIA_WALL_START_SECONDS,
                alternate_bars=bars,trade_census=census,quote_endpoint_status=dict(quote_status),
                quote_endpoints=len(keys),eligible_decisions=n,sampled_decisions=len(decisions),
                quote_comparison=dia_quote_comparison(decisions,mids,iex,sip),
                interpretation='Historical IEX DIA only, delayed SIP comparison only; no quote-derived bars, live receipt, strategy changes or trades.')
