"""Bot 2 data-only quality capture. No orders, signals or trade decisions.

Fetch same-window IEX and delayed SIP independently. Raw observations are
temporary (public repository); publish only aggregate quality diagnostics.
"""
import argparse
from hashlib import sha256
import zlib
from collections import Counter
from datetime import datetime
from math import isfinite
import json
import os
from pathlib import Path
import re
from unittest.mock import patch
from urllib.parse import urlencode, urlsplit, parse_qs
import bot2_data_cohort as cohort
import bot2_data_confidence as confidence
import bot2_strategy_quotes as strategy_quotes
import bot2_sip_commitment as sip_commitment
import bot2_confidence_experiment as confidence_experiment
import bot2_confidence_public as confidence_public
import bot2_gap_retry as gap_retry
import bot2_peer_breadth as peer_breadth

import bot2_expansion as x
import bot2_bridge as bridge
import bot2_sources as sources

M=x.M
P=x.r.PROXIES
FEEDS=('iex','sip')


def positive(v):
    return type(v) in (int,float) and isfinite(v) and v>0


def validate(frozen):
    w=frozen['window']; start,close=map(x.parse,(w['open'],w['close']))
    names=set(frozen['volumes'])
    prior=[x.parse(t) for t in frozen['prior']]
    made=x.parse(frozen['frozen_at'])
    if (frozen['feed']!='iex' or not 300<=len(names)<=500 or names.intersection(P)
            or not all(re.fullmatch('[A-Z]{1,5}',s) for s in names)
            or len(prior)!=14 or len({t.date() for t in prior})!=14
            or prior!=sorted(prior) or max(prior)>=start or made>=start
            or made.date()!=start.date() or start.date().isoformat()!=w['date']
            or not M-M<close-start<=7*60*M):
        raise ValueError('Invalid frozen IEX snapshot')
    for hist in frozen['volumes'].values():
        if len(hist)!=14 or any(len(v)!=78 for v in hist):
            raise ValueError('Invalid prior volume shape')
    return start,close


def prior_quality(hist,names,indices):
    counts=Counter()
    nulls=Counter()
    for s in names:
        if len(hist[s])!=14 or any(len(v)!=78 for v in hist[s]):
            raise ValueError('Invalid prior volume shape')
        for j in indices:
            counts[sum(positive(v[j]) for v in hist[s])]+=1
        for j,session in enumerate(hist[s]):
            nulls[j]+=sum(not positive(v) for v in session)
    return dict(symbols=len(names),blocks=len(indices),checks=sum(counts.values()),
                support={str(k):sum(n for obs,n in counts.items() if obs>=k) for k in (14,13,12,10)},
                histogram={str(k):counts[k] for k in range(15)},
                missing_by_prior_session=dict(sorted(nulls.items())))


def prior_report(frozen,watch=None):
    start,close=validate(frozen)
    w=frozen['window']
    indices=[n-1 for n in range(5,1+int((close-start)/(5*M)))
             if x.parse(w['entry_start'])<=start+n*5*M<x.parse(w['entry_end'])]
    names=sorted(frozen['volumes'])
    result=dict(session=w['date'],prior=frozen['prior'],
                opening=prior_quality(frozen['volumes'],names,[0]),
                entry=prior_quality(frozen['volumes'],names,indices))
    if watch is not None:
        if not set(watch)<=set(names) or len(watch)>50 or len(set(watch))!=len(watch):
            raise ValueError('Invalid watchlist')
        result['watch_entry']=prior_quality(frozen['volumes'],watch,indices)
    return result


def matched_cutoff(frozen,now):
    start,close=validate(frozen)
    if now.date()!=start.date():
        raise ValueError('Snapshot not from today')
    completed=min(now-20*M,close)
    bins=int((completed-start)/(5*M))
    return start+bins*5*M-M if bins>=5 else None


def data_quality(names,minute,native,start,cutoff):
    universe=set(names)|set(P)
    if set(minute)!=universe or set(native)!=universe:
        raise ValueError('Incomplete symbol response')
    expected=int((cutoff+M-start)/M); blocks=expected//5
    keys={start+i*M for i in range(expected)}
    native_keys={start+i*5*M for i in range(blocks)}
    valid={}; invalid=0
    for s,rows in minute.items():
        if not set(rows)<=keys:
            raise ValueError('Out-of-window minute')
        valid[s]={t:b for t,b in rows.items() if x.valid(b)}
        invalid+=len(rows)-len(valid[s])
    tallies=Counter()
    for s,rows in native.items():
        if not set(rows)<=native_keys:
            raise ValueError('Out-of-window native bar')
        if s not in names:
            continue
        for t in native_keys:
            b=rows.get(t)
            current=[valid[s].get(t+i*M) for i in range(5)]
            complete=all(current)
            if not b or not x.valid(b):
                tallies['missing_native_complete_minute' if complete else 'missing_both']+=1
            elif not complete:
                tallies['native_only']+=1
            elif (abs(sum(c['v'] for c in current)-b['v'])>1e-8 or
                  any(abs(a-b[k])>1e-8 for a,k in zip(
                      (current[0]['o'],max(c['h'] for c in current),
                       min(c['l'] for c in current),current[-1]['c']),('o','h','l','c')))):
                tallies['conflict']+=1
            else:
                tallies['agreement']+=1
    if sum(tallies.values())!=len(names)*blocks:
        raise ValueError('Data accounting mismatch')
    recent=sources.compare(valid,cutoff,names)
    return dict(expected_minutes=len(names)*expected,valid_minutes=sum(len(valid[s]) for s in names),
                invalid_minutes=invalid,expected_five_minute_blocks=len(names)*blocks,
                blocks=tallies,minute_symbols=sum(bool(valid[s]) for s in names),recent=recent,
                proxy_minutes={s:len(valid[s]) for s in P})


def sample_names(frozen,native):
    # Only original pre-open history and observed opening bars; no outcomes.
    start=x.parse(frozen['window']['open'])
    scores=[]
    for s,h in frozen['volumes'].items():
        opening=native[s].get(start)
        prior=[day[0] for day in h if positive(day[0])]
        if not opening or not x.valid(opening) or len(prior)<12:
            continue
        ratio=opening['v']/(sum(prior)/len(prior))
        if ratio>=1 and opening['v']*opening['c']>=100000:
            coverage=sum(all(positive(d[j]) for d in h) for j in range(4,68))
            scores.append((coverage,ratio,s))
    return list(P)+[s for _,_,s in sorted(scores,key=lambda row:(-row[0],-row[1],row[2]))[:10]]


def quote_quality(names,stamps,feed,records=None):
    counts=Counter()
    for stamp in stamps:
        for s in names:
            try:
                pre,post,status=x.r.quote_pair(s,stamp,feed)
                counts[status]+=1
                if records is not None:
                    records[s+'/'+stamp.isoformat()]=[pre,post,status]
            except Exception as exc:
                counts['provider_'+type(exc).__name__]+=1
    return dict(symbols=len(names),stamps=[t.isoformat() for t in stamps],
                expected=len(names)*len(stamps),statuses=counts)


def quote_snapshot(names,quality_names,clock=None,records=None):
    """One GET per batch; age measured as each response arrives, not at end.

    No use for trading decisions. A quote may be unchanged rather than stale
    in reality; the report measures only observed timestamp freshness.
    """
    clock=clock or (lambda:datetime.now(x.e.NY))
    chosen=set(quality_names)
    if len(set(names))!=len(names) or not chosen<=set(names):
        raise ValueError('Invalid quote sample')
    # Keep the prespecified quality cohort and benchmarks in the final
    # single response. No additional GETs: partition the remaining names
    # across the same ceil(N/100) total batches. This is data-only sampling.
    priority=[s for s in names if s in chosen or s in P]
    if len(priority)>100:raise ValueError('Priority quote sample too large')
    others=[s for s in names if s not in priority]
    request_count=(len(names)+99)//100
    final_size=max(len(priority),len(names)-100*max(0,request_count-1))
    tail_count=final_size-len(priority)
    tail=others[-tail_count:] if tail_count else []
    front=others[:-tail_count] if tail_count else others
    batch_plan=[front[i:i+100] for i in range(0,len(front),100)]
    if priority or tail:batch_plan.append(tail+priority)
    if len(batch_plan)!=request_count:raise ValueError('Quote batch accounting mismatch')
    rows={};stamps={}
    batches=[]
    began=clock()
    for batch in batch_plan:
        started=clock()
        try:
            response=x.r.historical_get('/v2/stocks/quotes/latest?'+
                urlencode(dict(symbols=','.join(batch),feed='iex')))
            received=clock()
            quotes=response.get('quotes') or {}
            if not isinstance(quotes,dict) or not set(quotes)<=set(batch):
                raise ValueError('Unexpected quote response')
            for symbol in batch:
                q=quotes.get(symbol)
                if not q:
                    status='missing'
                else:
                    try:
                        stamp=x.parse(q['t'])
                        if stamp.utcoffset() is None or not all(
                                positive(q[k]) for k in ('bp','ap','bs','as')) or q['bp']>=q['ap']:
                            raise ValueError('Invalid quote')
                        age=(received-stamp).total_seconds()
                        stamps[symbol]=stamp
                        status=('future' if age<0 else 'age_le_2s' if age<=2 else
                                'age_2_to_5s' if age<=5 else 'age_5_to_60s' if age<=60 else
                                'age_gt_60s')
                    except (KeyError,TypeError,ValueError,OverflowError):
                        status='invalid'
                rows[symbol]=status
                if records is not None:
                    records[symbol]=dict(received=received.isoformat(),quote=q,status=status)
            batches.append(dict(requested=len(batch),received_at=received.isoformat(),
                                duration_seconds=(received-started).total_seconds()))
        except Exception as exc:
            received=clock()
            for symbol in batch:
                rows[symbol]='request_error'
            batches.append(dict(requested=len(batch),received_at=received.isoformat(),
                                reason=type(exc).__name__,http=getattr(exc,'code',None)))
    completed=clock()
    # Degrade valid timestamps to one common cutoff; never reclassify
    # missing, malformed, request-error or future-at-receipt quotes as valid.
    common=dict(rows)
    for symbol,stamp in stamps.items():
        if not rows[symbol].startswith('age_'):continue
        age=(completed-stamp).total_seconds()
        common[symbol]=('future' if age<0 else 'age_le_2s' if age<=2 else
                        'age_2_to_5s' if age<=5 else 'age_5_to_60s' if age<=60 else 'age_gt_60s')
    def summarize(group,source=rows):
        counts=Counter(source[s] for s in group)
        return dict(requested=len(group),counts=dict(counts),
                    within_2s=counts['age_le_2s'],
                    within_5s=counts['age_le_2s']+counts['age_2_to_5s'],
                    within_60s=counts['age_le_2s']+counts['age_2_to_5s']+counts['age_5_to_60s'])
    groups={'universe':[s for s in names if s not in P],
            'quality_cohort':[s for s in names if s in chosen],
            'benchmarks':[s for s in names if s in P]}
    monotone=began<=completed and all(
        a<=b for a,b in zip([began]+[x.parse(b['received_at']) for b in batches],
                            [x.parse(b['received_at']) for b in batches]+[completed]))
    joint=({label:summarize(group,common) for label,group in groups.items()}
           if monotone else None)
    return dict(started=began.isoformat(),completed=completed.isoformat(),batches=batches,
                batch_policy='priority_final_single_response_v1',priority_requested=len(priority),
                common_cutoff=dict(status='ok' if monotone else 'unavailable',
                                   through=completed.isoformat(),groups=joint),
                **{label:summarize(group) for label,group in groups.items()})


def private_write(path,payload):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as fp:
        json.dump(payload,fp,allow_nan=False)


def gap_sample(names,minute,native,start,cutoff):
    """At most one real absent minute per symbol in a valid native block."""
    found={}
    for s in names:
        for stamp,b in native[s].items():
            if not x.valid(b) or stamp+4*M>cutoff:
                continue
            for i in range(5):
                t=stamp+i*M
                if start<=t<=cutoff and t not in minute[s] and (s not in found or t>found[s]):
                    found[s]=t
    # Deterministic ordering independent of prices, returns or strategy outcomes.
    return sorted(found.items(),key=lambda kv:sha256(
        (start.date().isoformat()+'/'+kv[0]).encode()).hexdigest())


def trade_gap_status(symbol,stamp):
    params=dict(symbols=symbol,start=stamp.isoformat(),end=(stamp+M).isoformat(),
                feed='iex',limit=10000,sort='asc')
    try:
        payload=x.r.historical_get('/v2/stocks/trades?'+urlencode(params))
        if payload.get('next_page_token'):
            return 'truncated'
        grouped=payload.get('trades')
        if grouped is None:
            return 'no_reported_trade' if 'trades' in payload else 'invalid_response'
        if not isinstance(grouped,dict) or not set(grouped)<={symbol}:
            return 'invalid_response'
        rows=grouped.get(symbol) or []
        if not isinstance(rows,list):
            return 'invalid_response'
        count=0
        for t in rows:
            when=x.parse(t['t'])
            if when.utcoffset() is None or when<stamp or when>stamp+M:
                return 'invalid_response'
            if when==stamp+M:
                continue  # API end bound is inclusive; minute bound is exclusive.
            if not positive(t['p']) or not positive(t['s']):
                return 'invalid_response'
            count+=1
        return 'reported_trade' if count else 'no_reported_trade'
    except Exception as exc:
        return 'provider_'+type(exc).__name__


def gap_audit(names,quality_names,minute,native,start,cutoff):
    sample=gap_sample(names,minute,native,start,cutoff)
    selected=set(quality_names)
    result={}
    for label,group in [('quality_cohort',[v for v in sample if v[0] in selected]),
                        ('other_universe',[v for v in sample if v[0] not in selected])]:
        candidates=group[:6]
        counts=Counter(trade_gap_status(s,t) for s,t in candidates)
        result[label]=dict(candidate_symbols=len(group),sampled=len(candidates),statuses=dict(counts))
    return dict(interpretation='Reported trades may have ineligible bar conditions; never impute bars',
                sample_max=12,groups=result)



def benchmark_gap_audit(minute,native,start,cutoff):
    """Diagnose required market endpoints without replacing a proxy or price.

    One same-feed historical-trade request per benchmark with a missing or
    invalid endpoint; prefer the newest endpoint. Aggregate counts only.
    """
    if cutoff<start+21*M:
        raise ValueError('Need complete benchmark observation window')
    summaries={}
    for s in P:
        endpoints=[cutoff-i*M for i in (range(16) if s=='SPY' else (0,15))]
        absent=[t for t in endpoints if t not in minute[s]]
        invalid=[t for t in endpoints if t in minute[s] and not x.valid(minute[s][t])]
        summary=dict(required=len(endpoints),absent=len(absent),invalid=len(invalid))
        gaps=absent+invalid
        if gaps:
            stamp=max(gaps)
            block=start+((stamp-start)//(5*M))*5*M
            row=native[s].get(block)
            summary.update(sampled=1,minute_status='absent' if stamp in absent else 'invalid',
                           native_available=bool(row and x.valid(row)),
                           trade_status=trade_gap_status(s,stamp))
        else:
            summary['sampled']=0
        summaries[s]=summary
    return dict(sample_max=len(P),benchmarks=summaries,
                interpretation='Same-feed diagnosis only; no forward fill or proxy substitution')


def repeated_rows(names,first,second,start,cutoff,step):
    """Compare two same-feed, fixed-window GET responses; never fill gaps."""
    expected={start+j*step for j in range(int((cutoff-start)/step)+1)}
    if set(first)!=set(names) or set(second)!=set(names):
        raise ValueError('Repeat response population mismatch')
    counts=Counter()
    for s in names:
        if not set(first[s])<=expected or not set(second[s])<=expected:
            raise ValueError('Repeat response outside fixed window')
        for t in expected:
            a,b=first[s].get(t),second[s].get(t)
            if (a is not None and not x.valid(a)) or (b is not None and not x.valid(b)):
                counts['invalid_either']+=1
            elif a is None and b is None:
                counts['both_absent']+=1
            elif a is None:
                counts['recovered']+=1
            elif b is None:
                counts['lost']+=1
            elif all(a[k]==b[k] for k in ('o','h','l','c','v')):
                counts['identical_valid']+=1
            else:
                counts['revised_valid']+=1
    total=len(names)*len(expected)
    if sum(counts.values())!=total:
        raise ValueError('Repeat accounting mismatch')
    return dict(expected=total,counts=dict(counts))


def same_window_repeat(names,minute,native,start,cutoff,feed):
    """Bound repeat GETs to the preselected cohort and four benchmarks."""
    if feed not in FEEDS or len(names)>26 or set(names).intersection(P):
        raise ValueError('Unexpected repeat population or feed')
    all_names=list(names)+list(P)
    second_minute=x.minutes(start,cutoff,feed,all_names)
    second_native=bridge.five(all_names,start,cutoff,feed)
    result={}
    for label,group in (('quality_cohort',names),('benchmarks',P)):
        result[label]={}
        for key,a,b,step in (('minute',minute,second_minute,M),('native',native,second_native,5*M)):
            result[label][key]=repeated_rows(group,{s:a[s] for s in group},
                {s:b[s] for s in group},start,cutoff,step)
    return dict(feed=feed,through=cutoff.isoformat(),groups=result)

def temporary_size(scratch):
    """Measure potential compressed storage, without retaining or uploading raw."""
    raw=compressed=files=0
    for path in scratch.glob('*.json'):
        compressor=zlib.compressobj(level=6,wbits=31)
        with path.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):
                raw+=len(chunk);compressed+=len(compressor.compress(chunk))
        compressed+=len(compressor.flush());files+=1
    return dict(files=files,raw_bytes=raw,gzip_bytes_estimate=compressed)


def data_get_guard(base,path):
    # GET-only market-data route, no broker/account or trading endpoints.
    route=urlsplit(path)
    allowed=re.fullmatch(r'/v2/stocks/(?:bars|trades|quotes/latest|DIA/bars|[A-Z]{1,5}/quotes)',route.path)
    if base!=x.e.DATA or route.scheme or route.netloc or route.fragment or not allowed or not route.query:
        raise ValueError('Forbidden data-only route')
    return x.e.api(base,path)


def peer_quote_get(path):
    """Separate, narrow allowlist for the new historical multi-symbol GET."""
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':raise ValueError('Explicit read-only required')
    route=urlsplit(path)
    if route.scheme or route.netloc or route.fragment or route.path!='/v2/stocks/quotes':
        raise ValueError('Forbidden peer data-only route')
    q=parse_qs(route.query,strict_parsing=True,keep_blank_values=True)
    required={'symbols','start','end','feed','sort','limit','asof'}
    if (not required<=set(q) or set(q)-required-{'page_token'} or any(len(v)!=1 for v in q.values()) or
            q['feed']!=['iex'] or q['sort']!=['asc'] or q['limit']!=['10000'] or q['asof']!=['-']):
        raise ValueError('Forbidden peer quote parameters')
    names=q['symbols'][0].split(',')
    if (not 1<=len(names)<=gap_retry.PEER_QUOTE_BATCH_SIZE or len(set(names))!=len(names) or
            any(not re.fullmatch('[A-Z]{1,5}',s) for s in names) or
            ('page_token' in q and not 0<len(q['page_token'][0])<=4096)):
        raise ValueError('Forbidden peer quote roster or token')
    start,end=map(confidence.timestamp,(q['start'][0],q['end'][0]))
    if end-start!=5*M/60:raise ValueError('Peer quote window must be exactly five seconds')
    return x.e.api(x.e.DATA,path)


def capture(frozen,now,scratch,prior_quality_report=None,prior_artifact_created=None,prior_snapshot=None):
    if os.getenv('INTRADAY_PAPER_ORDERS')!='0':
        raise ValueError('Explicit read-only required')
    start,close=validate(frozen)
    cutoff=matched_cutoff(frozen,now)
    names=sorted(frozen['volumes']); all_names=names+list(P)
    quality_names=cohort.rank(frozen)
    status='waiting_for_matched_feed' if cutoff is None else ('closed' if cutoff==close-M else 'partial')
    out=dict(mode='PAPER_DRY_RUN',orders_submitted=0,session=frozen['window']['date'],
             status=status,through=None if cutoff is None else cutoff.isoformat(),
             snapshot_id=confidence.snapshot_id(frozen),
             captured_at=now.isoformat(),feeds={},raw_retention='temporary_runner_only',
             prior_iex=prior_report(frozen),quality_cohort=dict(
                 symbols=quality_names,source='prior IEX native availability, 26 diagnostic slots'))
    with patch.object(x.r,'api',side_effect=data_get_guard):
        if start<=now<close:
            # Read fresh quote snapshots first; SIP may not yet be available.
            records={}
            out['latest_iex_quotes']=sources.optional(quote_snapshot,all_names,quality_names,None,records)
            private_write(scratch/'iex-latest.json',records)
        if cutoff is None:
            out['temporary_size']=temporary_size(scratch)
            return out
        plan_keys=None; plan_meta={'status':'unavailable','reason':'IEX data unavailable'}
        strategy_records={}; initial_quote_samples={}; peer_records={}; sole_peer={}; dia_minutes={}; iex_raw=None
        for feed in FEEDS:
            try:
                native=bridge.five(all_names,start,cutoff,feed)
                minute=x.minutes(start,cutoff,feed,all_names)
                if feed=='iex':iex_raw=(minute,native)
                q=data_quality(names,minute,native,start,cutoff)
                dia_minutes[feed]={s:minute[s] for s in P}
                subset=set(quality_names)|set(P)
                q['quality_cohort']=data_quality(quality_names,
                    {s:minute[s] for s in subset},{s:native[s] for s in subset},start,cutoff)
                if feed=='iex':
                    q['trade_gap_audit']=gap_audit(names,quality_names,minute,native,start,cutoff)
                    q['benchmark_gap_audit']=benchmark_gap_audit(minute,native,start,cutoff)
                    q['single_symbol_gap_retry']=sources.optional(gap_retry.retry,names,quality_names,minute,start,cutoff,feed)
                    sample=sample_names(frozen,native)
                else:
                    # Same symbols/time on both feeds.
                    sample=out.get('sample',list(P))
                out['sample']=sample
                stamps=[start+i*M for i in (30,120,240,300)
                        if start+i*M<=cutoff-M and start+i*M<x.parse(frozen['window']['entry_end'])]
                # For partial captures measure most recent completed aligned boundary.
                if status=='partial':
                    stamp=cutoff-4*M
                    stamps=[stamp] if start+25*M<=stamp<x.parse(frozen['window']['entry_end']) else []
                quotes={}
                q['historical_quote_pairs']=quote_quality(sample,stamps,feed,quotes)
                initial_quote_samples[feed]=dict(quotes)  # before any strategy-key requests
                if feed=='iex':
                    planned=sources.optional(strategy_quotes.plan,frozen,minute,cutoff)
                    if planned['status']=='ok':
                        plan_keys,plan_meta=planned['data']
                    else:
                        plan_meta=planned
                    out['strategy_quote_plan']=plan_meta
                if plan_keys is not None:
                    q['strategy_quote_capture']=sources.optional(strategy_quotes.collect,plan_keys,feed,quotes,data_get_guard)
                else:
                    q['strategy_quote_capture']={'status':'unavailable','reason':'No IEX planned keys'}
                strategy_records[feed]=quotes
                if feed=='iex' and status=='closed':
                    def paired_core():
                        # Provider error/truncation is unobserved, not a failed
                        # quote or zero return. Do not publish internal ledgers.
                        observed={k:v for k,v in quotes.items() if v[2] in strategy_quotes.OBSERVED}
                        result=confidence_experiment.compare(frozen,minute,native,observed,feed,cutoff)
                        return confidence_public.public(result)
                    q['confidence_core_matrix']=sources.optional(paired_core)
                else:
                    q['confidence_core_matrix']={'status':'unavailable',
                        'reason':'closed IEX with frozen same-feed prior required'}
                q['confidence_shadow']=sources.optional(confidence.shadow_summary,frozen,minute,native,quotes,stamps,feed,cutoff,quality_names)
                q['entry_window_audit']=sources.optional(confidence.entry_window_audit,frozen,minute,native,feed,cutoff,sole_peer if feed=='iex' else None)
                def breadth_audit():
                    rows=peer_breadth.directions(frozen,minute,native,cutoff)
                    result=peer_breadth.aggregate(frozen,rows)
                    peer_records[feed]=rows
                    return result
                q['peer_breadth']=sources.optional(breadth_audit)
                q['same_window_repeat']=sources.optional(same_window_repeat,quality_names,minute,native,start,cutoff,feed)
                histories=None
                # Explicitly retrospective SIP historical comparison, never relabel IEX.
                if feed=='sip' and status=='closed':
                    try:
                        histories=x.history(names,[x.parse(t) for t in frozen['prior']],'sip')
                        q['prior_sip_cohort_receipt']=sources.optional(sip_commitment.prior_receipt,frozen,
                            {s:histories[s] for s in quality_names},quality_names)
                        q['prior_sip_retrospective']=prior_quality(histories,names,
                                list(range(4,min(78,int((x.parse(frozen['window']['entry_end'])-start)/(5*M))-1))))
                        # Commit the next eligible prior history using already
                        # fetched SIP rows; publish only digest and counts.
                        q['sip_prior_commitments']={
                            label:sources.optional(sip_commitment.create,frozen,histories,native,cutoff,now,roster)
                            for label,roster in (('universe',names),('quality_cohort',quality_names))}
                        if prior_quality_report is not None and prior_artifact_created is not None:
                            # Recover removed names only once (universe first).
                            # Old-cohort verification may use those same rows;
                            # never request a second batch for a failed recovery.
                            shared_prior=dict(histories)
                            def verify_prior(label):
                                if prior_snapshot is None:
                                    return dict(status='unavailable',reason='prior frozen roster not recovered')
                                old=prior_quality_report
                                if (old['mode']!='PAPER_DRY_RUN' or old['orders_submitted']!=0
                                        or old['status']!='closed' or old['raw_retention']!='temporary_runner_only'):
                                    raise ValueError('Expected prior closed data-only artifact')
                                c=old['feeds']['sip']['quality']['sip_prior_commitments'][label]
                                if c['status']!='ok':return {'status':'unavailable','reason':'prior commitment unavailable'}
                                if c['data']['source_session']!=old['session']:
                                    raise ValueError('Prior commitment session mismatch')
                                audit=sip_commitment.audit_commitment(old,prior_snapshot,prior_artifact_created,label)
                                if audit['status']!='published_metadata_valid':return audit
                                old_names=set(prior_snapshot['volumes'])
                                removed=sorted(old_names-set(names))
                                if (len(removed)>26 or c['data']['opens']!=frozen['prior']):
                                    return {'status':'unavailable','reason':'Prior dates or roster outside bounded recovery'}
                                if label=='universe' and removed:
                                    recovered=x.history(removed,[x.parse(t) for t in frozen['prior']],'sip')
                                    if set(recovered)!=set(removed):raise ValueError('Unexpected removed-symbol recovery')
                                    shared_prior.update(recovered)
                                return sip_commitment.verify_rolling(c['data'],prior_snapshot,frozen,
                                    shared_prior,prior_artifact_created,label=label)
                            q['sip_prior_verification']={
                                label:sources.optional(verify_prior,label)
                                for label in ('universe','quality_cohort')}
                        else:
                            q['sip_prior_verification']={'status':'unavailable','reason':'no prior closed commitment artifact'}
                    except Exception as exc:
                        q['prior_sip_retrospective']=dict(status='unavailable',reason=type(exc).__name__)
                        q.setdefault('prior_sip_cohort_receipt',dict(status='unavailable',reason=type(exc).__name__))
                        q.setdefault('sip_prior_commitments',dict(status='unavailable',reason=type(exc).__name__))
                        q.setdefault('sip_prior_verification',dict(status='unavailable',reason=type(exc).__name__))
                if feed=='sip' and status=='closed':
                    # Research-only, fixed 26-stock prior cohort. Compare two
                    # raw five-minute endpoint windows after the original
                    # commitment/verification; never replace their inputs.
                    if close-start==390*M:
                        q['sip_volume_path_probe']=sources.optional(
                            sip_commitment.endpoint_probe,frozen,native,cutoff,now,x.paged)
                    else:
                        q['sip_volume_path_probe']={'status':'unavailable','reason':'regular full session required'}
                if feed=='sip' and status=='partial':
                    def prior_receipt():
                        # Bounded: 14 prior regular dates, one batch of <=26 stocks
                        # each. No current-session data or strategy use.
                        hist=x.history(quality_names,[x.parse(t) for t in frozen['prior']],'sip')
                        return sip_commitment.prior_receipt(frozen,hist,quality_names)
                    q['prior_sip_cohort_receipt']=sources.optional(prior_receipt)
                out['feeds'][feed]=dict(status='ok',quality=q)
                # No raw transfer or public upload. File is accessible only within this runner.
                path=scratch/(feed+'.json')
                private_write(path,dict(feed=feed,through=cutoff.isoformat(),native=native_pack(native),
                                   minute=native_pack(minute),quotes=quotes,prior=histories))
            except Exception as exc:
                out['feeds'][feed]=dict(status='unavailable',reason=type(exc).__name__,
                                       http=getattr(exc,'code',None))
        # Run only after normal feed capture. Never supply results to strategies.
        if out['feeds'].get('iex',{}).get('status')=='ok' and 'iex' in dia_minutes:
            out['dia_recovery_paths']=sources.optional(gap_retry.dia_paths,frozen,dia_minutes['iex'],
                dia_minutes.get('sip') if out['feeds'].get('sip',{}).get('status')=='ok' else None,cutoff)
        else:
            out['dia_recovery_paths']={'status':'unavailable','reason':'IEX matched data required'}
        if set(peer_records)==set(FEEDS) and all(out['feeds'][f]['status']=='ok' for f in FEEDS):
            out['peer_breadth_matched']=sources.optional(peer_breadth.matched,frozen,peer_records['iex'],peer_records['sip'],
                sole_peer if out['feeds']['iex']['quality']['entry_window_audit']['status']=='ok' else None)
        else:
            out['peer_breadth_matched']={'status':'unavailable','reason':'matched feed directions required'}
        # Separate optional, retrospective data-only research. First test the
        # entire completed window with already-fetched native ranges (no GETs),
        # then time-only full-roster historical quotes with an isolated quota.
        # Never give new directions back to confidence, strategy or order code.
        if iex_raw is not None and set(peer_records)==set(FEEDS) and all(out['feeds'][f]['status']=='ok' for f in FEEDS):
            im,inn=iex_raw;left,right=peer_records['iex'],peer_records['sip']
            def range_recovery():
                maps=peer_breadth.recovery_maps(frozen,left,im,inn)
                return peer_breadth.recovery_audit(frozen,maps,right)
            out['peer_range_recovery']=sources.optional(range_recovery)
            # No new requests: isolate the cause of coverage loss by entry time.
            out['peer_temporal_detail']=sources.optional(peer_breadth.temporal_detail,frozen,left,right,im,inn)
            def quote_recovery():
                meta,decisions,bands,states=gap_retry.peer_quote_capture(frozen,cutoff,peer_quote_get)
                maps=peer_breadth.recovery_maps(frozen,left,im,inn,bands,decisions)
                report=peer_breadth.recovery_audit(frozen,maps,right,im,inn,bands,dia_minutes['sip']['DIA'],cutoff)
                out['peer_temporal_quote_detail']=sources.optional(peer_breadth.temporal_quote_detail,frozen,maps,states)
                if out['peer_temporal_detail']['status']=='ok' and out['peer_temporal_quote_detail']['status']=='ok':
                    out['peer_endpoint_recovery']=sources.optional(peer_breadth.endpoint_complement,frozen,maps,right,im,inn,bands,dia_minutes['sip']['DIA'],cutoff)
                # Counts only; group-level freshness, no individual quotes.
                populations={'universe':names,'quality_cohort':quality_names,'DIA':['DIA']}
                group_status={g:dict(Counter(row[s] for row in states.values() for s in roster)) for g,roster in populations.items()}
                return dict(capture=meta,group_endpoint_status=group_status,evaluation=report)
            out['peer_quote_recovery']=sources.optional(quote_recovery)
            out.setdefault('peer_temporal_quote_detail',{'status':'unavailable','reason':'sampled quote recovery unavailable'})
            out.setdefault('peer_endpoint_recovery',{'status':'unavailable','reason':'sampled quote recovery unavailable'})
        else:
            out['peer_range_recovery']={'status':'unavailable','reason':'matched feed directions and IEX ranges required'}
            out['peer_temporal_detail']={'status':'unavailable','reason':'matched feed directions and IEX ranges required'}
            out['peer_quote_recovery']={'status':'unavailable','reason':'matched feed directions required'}
            out['peer_temporal_quote_detail']={'status':'unavailable','reason':'matched feed directions required'}
            out['peer_endpoint_recovery']={'status':'unavailable','reason':'matched feed directions required'}
        if plan_keys is not None and set(strategy_records)==set(FEEDS):
            out['strategy_quote_matched']=strategy_quotes.paired(plan_keys,strategy_records['iex'],strategy_records['sip'])
            # Capacity-only shadow, on the observations available before the
            # original strategy-key requests. No new calls or altered order.
            def budget_shadow():
                return strategy_quotes.plan_requests(plan_keys,initial_quote_samples['iex'],
                                                     initial_quote_samples['sip'])['meta']
            out['strategy_quote_budget_shadow']=sources.optional(budget_shadow)
        else:
            out['strategy_quote_matched']={'status':'unavailable','reason':'matched plan and feed records required'}
            out['strategy_quote_budget_shadow']={'status':'unavailable','reason':'matched plan and feed records required'}
    out['temporary_size']=temporary_size(scratch)
    return out


def native_pack(data):
    return {s:{t.isoformat():b for t,b in rows.items()} for s,rows in data.items()}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('output',type=Path)
    parser.add_argument('--scratch',type=Path,required=True)
    parser.add_argument('--prior-quality',type=Path)
    parser.add_argument('--prior-artifact-created')
    parser.add_argument('--prior-snapshot',type=Path)
    args=parser.parse_args()
    if not args.scratch.is_dir():
        raise ValueError('Require private runner temporary directory')
    snapshot=json.loads(args.snapshot.read_text())
    if bool(args.prior_quality)!=bool(args.prior_artifact_created):
        raise ValueError('Prior artifact and creation evidence must be supplied together')
    older=json.loads(args.prior_quality.read_text()) if args.prior_quality else None
    if args.prior_snapshot and older is None:raise ValueError('Prior snapshot requires prior report')
    prior_snapshot=json.loads(args.prior_snapshot.read_text()) if args.prior_snapshot else None
    report=capture(snapshot,datetime.now(x.e.NY),args.scratch,older,args.prior_artifact_created,prior_snapshot)
    with args.output.open('x') as f:
        json.dump(report,f,allow_nan=False)
    print('Data-only quality:',report['status'],{k:v['status'] for k,v in report.get('feeds',{}).items()})


if __name__=='__main__':
    main()

