"""Shadow data-confidence diagnostics. Never trading eligibility or P&L.
No networking. Inputs must be one feed and a frozen window, with only
observations available strictly before that decision. Public artifacts have
aggregate coverage only; do not reconstruct stock-level joint coverage.
"""
from collections import Counter
from datetime import datetime, timedelta
from math import ceil
from hashlib import sha256
from pathlib import Path
import argparse
import json
import bot2_data_cohort as cohort

M=timedelta(minutes=1)
PROXIES=('SPY','QQQ','IWM','DIA')
FEEDS=('iex','sip')


def timestamp(value):
    t=datetime.fromisoformat(value) if isinstance(value,str) else value
    if not isinstance(t,datetime) or t.utcoffset() is None:
        raise ValueError('Timezone-aware timestamp required')
    return t


def valid(bar):
    return isinstance(bar,dict) and all(cohort.positive(bar.get(k)) for k in ('o','h','l','c','v')) and bar['l']<=min(bar['o'],bar['c'])<=max(bar['o'],bar['c'])<=bar['h']


def snapshot_id(snapshot):
    # Same canonical digest already used by the confidence comparison.
    # The digest identifies the frozen input; no raw history is published.
    return sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':'),
                             allow_nan=False).encode()).hexdigest()


def prior_rank(snapshot,limit=26):
    """Prior-only worst-session then total coverage; no price or outcome."""
    cohort.validate(snapshot)
    if type(limit) is not int or not 1<=limit<=50:
        raise ValueError('Invalid sample size')
    bins=cohort.indices(snapshot)
    scored={}
    for s,rows in snapshot['volumes'].items():
        if sum(cohort.positive(d[0]) for d in rows)<12:
            continue
        daily=[sum(cohort.positive(d[j]) for j in bins) for d in rows]
        scored[s]=(min(daily),sum(daily))
    return sorted(scored,key=lambda s:(-scored[s][0],-scored[s][1],s))[:limit]


def next_session(source,later):
    """Evaluate two frozen cohorts identically, on an independent later archive."""
    baseline=cohort.rank(source)
    alternative=prior_rank(source)
    return dict(selection_session=source['window']['date'],evaluation_archive=later['window']['date'],
        method='prior worst-day native availability then total, alphabetical ties',
        overlap=len(set(baseline)&set(alternative)),baseline=cohort.next_coverage(source,later,baseline),
        alternative=cohort.next_coverage(source,later,alternative),
        all_names=cohort.next_coverage(source,later,list(source['volumes'])),
        limitation='One later session; no minute, quote, market or profitability conclusion')


def prior_quote(q,decision):
    """Use only a valid, strictly pre-decision quote at most 5 seconds old."""
    if q is None:
        return 'unavailable'
    try:
        t=timestamp(q['t'])
        if not all(cohort.positive(q[k]) for k in ('bp','ap','bs','as')) or not q['bp']<q['ap']:
            return 'invalid'
        age=(decision-t).total_seconds()
        if age<=0:
            return 'not_prior'
        return 'fresh' if age<=5 else 'stale'
    except (ValueError,TypeError,KeyError,OverflowError):
        return 'invalid'


def benchmark_context(minute,decision):
    """Fixed 15-minute sign comparison, same feed and decision.
    Missing DIA means agreement unknown, not agreement with three proxies.
    """
    stamp=timestamp(decision)-M
    earlier=stamp-15*M
    signs={}
    for symbol in PROXIES:
        a,b=(minute[symbol].get(t) for t in (earlier,stamp))
        if valid(a) and valid(b):
            signs[symbol]=(b['c']>a['c'])-(b['c']<a['c'])
        else:
            signs[symbol]=None
    def all_advancing(names):
        values=[signs[s] for s in names]
        return None if None in values else all(v>0 for v in values)
    three=all_advancing(('SPY','QQQ','IWM'))
    four=all_advancing(PROXIES)
    return dict(three_all_advancing=three,four_all_advancing=four,
                agreement=None if three is None or four is None else three==four,
                missing_endpoints=sum(v is None for v in signs.values()))


def at_decision(snapshot,minute,native,quotes,decision,feed,source_through):
    """Return per-stock diagnostic scores; only raw in-memory inputs.

    'index' is the minimum of measured price continuity, prior volume support,
    benchmark completeness and peer support (0–100); hard quote/native
    vetoes reduce it to zero. Unobserved quote or prior means null score.
    No value can substitute for unavailable data. Null prior support
    on SIP: the frozen native volumes are IEX only. A retrospective pass is
    never permission to trade; after-decision quotes/bars are not consumed.
    """
    cohort.validate(snapshot)
    if feed not in FEEDS:
        raise ValueError('Unknown feed')
    decision=timestamp(decision);through=timestamp(source_through)
    w=snapshot['window'];start=timestamp(w['open']);end=timestamp(w['entry_end']);close=timestamp(w['close'])
    if not start+25*M<=decision<end or (decision-start)%(5*M) or not decision-M<=through<close:
        raise ValueError('Decision outside completed entry window')
    names=set(snapshot['volumes']);universe=names|set(PROXIES)
    if set(minute)!=universe or set(native)!=universe or not set(quotes)<=universe:
        raise ValueError('Missing/foreign symbol maps')
    stamp=decision-M;earlier=stamp-15*M
    endpoints={s:([stamp-i*M for i in range(16)] if s=='SPY' else [stamp,earlier]) for s in PROXIES}
    gaps={s:sum(not valid(minute[s].get(t)) for t in ts) for s,ts in endpoints.items()}
    expected_proxy=sum(map(len,endpoints.values()))
    market_fraction=(expected_proxy-sum(gaps.values()))/expected_proxy
    paired={s for s in names if valid(minute[s].get(stamp)) and valid(minute[s].get(earlier))}
    j=int((decision-start)/(5*M))-1
    rows={}
    for s in sorted(names):
        present=sum(valid(minute[s].get(stamp-i*M)) for i in range(22))
        current_native=valid(native[s].get(decision-5*M))
        prior=(sum(cohort.positive(d[j]) for d in snapshot['volumes'][s])
               if feed=='iex' else None)
        peers=len(paired-{s});needed=max(5,ceil(.75*(len(names)-1)))
        quote=prior_quote(quotes.get(s),decision) if s in quotes else 'not_sampled'
        reasons=[]
        if present!=22:reasons.append('minute_gap')
        if not current_native:reasons.append('native_volume_missing')
        if prior!=14:reasons.append('prior_volume_unavailable' if prior is None else 'prior_volume_incomplete')
        if any(gaps.values()):reasons.append('benchmark_gap')
        if peers<needed:reasons.append('peer_coverage')
        if quote!='fresh':reasons.append('quote_'+quote)
        # Native presence never fills a missing price or overrides a stale quote.
        parts=[present/22,market_fraction,min(1,peers/needed)]
        if prior is not None:parts.append(prior/14)
        index=(None if prior is None or quote in ('unavailable','not_sampled') else
               round(100*min(parts),2) if current_native and quote=='fresh' else 0.)
        rows[s]=dict(index=index,
            price_minutes=present,prior_blocks=prior,native_available=current_native,
            quote_status=quote,peers=peers,screen_complete=not reasons,reasons=reasons)
    return dict(feed=feed,decision=decision.isoformat(),benchmark_missing=gaps,
                expected_peer_count=max(5,ceil(.75*(len(names)-1))),rows=rows,
                benchmark_context=benchmark_context(minute,decision),
                interpretation='Historical diagnostic only; no trading decisions or fill assumptions')



def shadow_summary(snapshot,minute,native,quote_records,stamps,feed,source_through,quality_names):
    """Use known historical pre-quotes only; public output is aggregate.

    Do not use the post-decision quote or later live snapshot. Quote coverage
    must remain explicit because pairs are only sampled for some symbols.
    """
    if len(set(quality_names))!=len(quality_names) or not set(quality_names)<=set(snapshot['volumes']):
        raise ValueError('Invalid quality cohort')
    reports=[]
    for decision in stamps:
        decision=timestamp(decision)
        quotes={}
        for s in snapshot['volumes']:
            key=s+'/'+decision.isoformat()
            if key in quote_records:
                record=quote_records[key]
                if not isinstance(record,(list,tuple)) or len(record)!=3:
                    raise ValueError('Invalid quote record')
                quotes[s]=record[0]  # strictly pre-decision; never use post
        row=at_decision(snapshot,minute,native,quotes,decision,feed,source_through)
        groups={}
        for label,names in (('universe',snapshot['volumes']),('quality_cohort',quality_names)):
            data=[row['rows'][s] for s in names]
            reasons=Counter(k for item in data for k in item['reasons'])
            buckets=Counter('unobserved' if item['index'] is None else
                            '100' if item['index']==100 else
                            '0' if item['index']==0 else
                            '1_to_79' if item['index']<80 else '80_to_99'
                            for item in data)
            groups[label]=dict(symbols=len(data),index_buckets=dict(buckets),
                complete=sum(item['screen_complete'] for item in data),
                known_quote=sum(item['quote_status'] not in ('not_sampled','unavailable') for item in data),
                reasons=dict(reasons))
        reports.append(dict(decision=row['decision'],benchmark_missing=row['benchmark_missing'],
                            expected_peer_count=row['expected_peer_count'],groups=groups,
                            benchmark_context=row['benchmark_context']))
    return dict(feed=feed,source_through=timestamp(source_through).isoformat(),decisions=reports,
                interpretation='Data completeness shadow only; no portfolio or trade selection')

def _direction(a,b):
    if not valid(a) or not valid(b):
        return None
    return (b['c']>a['c'])-(b['c']<a['c'])


def entry_window_audit(snapshot,minute,native,feed,source_through,sole_peer_out=None):
    """Aggregate every completed aligned entry boundary, not just quote samples.

    No orders, strategy decisions, quote requests, prices, or symbol-level
    observations in the result. Strict prequote completeness uses exactly
    the existing shadow requirements except the quote itself. A separate
    native-DIA sensitivity measures *coverage headroom*, not imputed minute
    prices, direction agreement on missing observations, or entry eligibility.
    """
    cohort.validate(snapshot)
    if feed not in FEEDS:
        raise ValueError('Unknown feed')
    w=snapshot['window']
    start,end,close=map(timestamp,(w['open'],w['entry_end'],w['close']))
    through=timestamp(source_through)
    if not start<=through<close or (through-start)%M:
        raise ValueError('Expected aligned same-session cutoff')
    names=set(snapshot['volumes'])
    if set(minute)!=names|set(PROXIES) or set(native)!=set(minute):
        raise ValueError('Missing/foreign symbol maps')
    if any(t<start or t>through or (t-start)%M for rows in minute.values() for t in rows):
        raise ValueError('Minute map outside observed window')
    if any(t<start or t+4*M>through or (t-start)%(5*M) for rows in native.values() for t in rows):
        raise ValueError('Native map outside completed blocks')
    selected=cohort.rank(snapshot)
    groups={'universe':sorted(names),'quality_cohort':selected}
    counts={label:Counter() for label in groups}
    missing={label:Counter() for label in groups}
    sole={label:Counter() for label in groups}
    masks={label:Counter() for label in groups}
    proxy={s:Counter() for s in PROXIES}
    market=Counter()
    expected=0
    sole_peer={}
    decision=start+25*M
    entry_start=timestamp(w['entry_start'])
    while decision<end and decision-M<=through:
        if decision<entry_start:
            decision+=5*M
            continue
        expected+=1
        r=at_decision(snapshot,minute,native,{},decision,feed,through)
        gaps=r['benchmark_missing']
        strict=not any(gaps.values())
        dia_only=bool(gaps['DIA']) and not any(gaps[s] for s in PROXIES if s!='DIA')
        market['strict_four_complete']+=int(strict)
        market['only_dia_missing']+=int(dia_only)
        market['other_proxy_missing']+=int(not strict and not dia_only)
        minute_signs={};native_signs={}
        for s in PROXIES:
            a,b=(minute[s].get(t) for t in (decision-16*M,decision-M))
            na,nb=(native[s].get(t) for t in (decision-20*M,decision-5*M))
            md,nd=_direction(a,b),_direction(na,nb)
            minute_signs[s]=md;native_signs[s]=nd
            p=proxy[s]
            p['required_minutes_missing']+=gaps[s]
            p['valid_minute_direction']+=int(md is not None)
            p['valid_native_direction']+=int(nd is not None)
            if md is None:
                p['native_pair_minute_pair_missing' if nd is not None else 'both_pairs_missing']+=1
            elif nd is None:
                p['minute_pair_native_pair_missing']+=1
            else:
                p['matched_direction_agree' if md==nd else 'matched_direction_disagree']+=1
                p['matched_exact_closes' if a['c']==na['c'] and b['c']==nb['c'] else 'matched_close_difference']+=1
        dia_native=dia_only and native_signs['DIA'] is not None
        market['only_dia_missing_native_pair_available']+=int(dia_native)
        if all(v is not None for v in minute_signs.values()) and all(v is not None for v in native_signs.values()):
            m=sum(v>0 for v in minute_signs.values())
            n=sum(v>0 for v in native_signs.values())
            market['matched_advancing_count_agree' if m==n else 'matched_advancing_count_disagree']+=1
        else:
            market['matched_advancing_count_unknown']+=1
        if sole_peer_out is not None:
            sole_peer[decision.isoformat()]={s for s,row in r['rows'].items()
                                             if set(row['reasons'])-{'quote_not_sampled'}=={'peer_coverage'}}
        for label,roster in groups.items():
            c=counts[label]
            for s in roster:
                row=r['rows'][s]
                # With no historical quote observations, quote_not_sampled
                # is deliberately excluded from the *prequote* denominator.
                reasons=set(row['reasons'])-{'quote_not_sampled'}
                c['slots']+=1
                missing[label].update(reasons)
                masks[label]['|'.join(sorted(reasons)) or '-']+=1
                if len(reasons)==1:
                    sole[label].update(reasons)
                c['strict_prequote_complete']+=int(not reasons)
                c['multiple_missing_inputs']+=int(len(reasons)>1)
                c['prior_unavailable']+=int('prior_volume_unavailable' in reasons)
                c['price_native_market_peer_complete']+=int(not (reasons-{'prior_volume_unavailable','prior_volume_incomplete'}))
                # Neither missing prior nor any other veto is removed.
                c['only_dia_gap_native_pair_headroom']+=int(dia_native and reasons=={'benchmark_gap'})
        decision+=5*M
    evaluated={}
    for label,roster in groups.items():
        c=counts[label]
        if c['slots']!=expected*len(roster) or c['strict_prequote_complete']+sum(sole[label].values())+c['multiple_missing_inputs']!=c['slots']:
            raise ValueError('Prequote accounting mismatch')
        evaluated[label]=dict(symbols=len(roster),**{k:c[k] for k in (
            'slots','strict_prequote_complete','multiple_missing_inputs','prior_unavailable',
            'price_native_market_peer_complete','only_dia_gap_native_pair_headroom')},
            missing_input_slots=dict(missing[label]),sole_missing_input_slots=dict(sole[label]),
            missing_input_patterns=dict(sorted(masks[label].items())))
    for p in proxy.values():
        if sum(p[k] for k in ('native_pair_minute_pair_missing','both_pairs_missing',
                'minute_pair_native_pair_missing','matched_direction_agree','matched_direction_disagree'))!=expected:
            raise ValueError('Benchmark pair accounting mismatch')
    if sole_peer_out is not None:
        # In-memory diagnostic sidecar only; never serialized as part of report.
        sole_peer_out.update(sole_peer)
    return dict(schema_version=1,snapshot_id=snapshot_id(snapshot),feed=feed,session=w['date'],through=through.isoformat(),
                status='closed' if through==close-M else 'partial',
                entry_decisions=expected,groups=evaluated,benchmark_windows=dict(market),
                proxies={s:dict(p) for s,p in proxy.items()},
                interpretation='Prequote coverage only. Missing prior remains unknown; no quote or strategy qualification. Native close can predate minute endpoint; no price replacement or signal inference.')


def intersection_bounds(n,counts):
    """Sharp marginal-only bounds; no independence assumption."""
    if type(n) is not int or n<=0 or not counts or any(type(c) is not int or not 0<=c<=n for c in counts):
        raise ValueError('Invalid marginal counts')
    return max(0,sum(counts)-(len(counts)-1)*n),min(counts)


def aggregate(report):
    """Matched-cutoff per-population price/context coverage; no false joins.

    Latest quotes refer to receipt times AFTER matched cutoff. Do not combine
    their counts with historical price data as if concurrent. Sampled quote
    pairs are not whole-cohort coverage.
    """
    if report['mode']!='PAPER_DRY_RUN' or report['orders_submitted']!=0 or report.get('raw_retention')!='temporary_runner_only':
        raise ValueError('Expected zero-order dry run')
    if report['status'] not in ('partial','closed') or not report.get('through'):
        raise ValueError('Matched capture required')
    if timestamp(report['through']).date().isoformat()!=report['session']:
        raise ValueError('Invalid matched cutoff')
    if len(report['quality_cohort']['symbols'])!=26 or len(set(report['quality_cohort']['symbols']))!=26:
        raise ValueError('Expected fixed 26 names')
    out={}
    for feed in FEEDS:
        grp=report['feeds'].get(feed,{})
        if grp.get('status')!='ok':
            out[feed]={'status':'unavailable'}
            continue
        q=grp['quality'];groups={}
        cohort_minutes=q['quality_cohort']['expected_minutes']
        if type(cohort_minutes) is not int or cohort_minutes<=0 or cohort_minutes%26:
            raise ValueError('Invalid cohort denominator')
        minutes=cohort_minutes//26
        total=q['expected_minutes']
        if type(total) is not int or total<=0 or total%minutes:
            raise ValueError('Invalid universe denominator')
        total_names=total//minutes
        peer_needed=max(5,ceil(.75*(total_names-1)))
        global_pairs=q['recent']['peer_pairs']
        if type(global_pairs) is not int or not 0<=global_pairs<=total_names:
            raise ValueError('Invalid global pair count')
        for label,n,g in [('universe',total_names,q),('quality_cohort',26,q['quality_cohort'])]:
            recent=g['recent'];full=recent['full22'];pair=recent['peer_pairs']
            intersection_bounds(n,[full,pair])
            if full>pair or pair>global_pairs:
                raise ValueError('Continuous 22 minutes must include peer endpoints')
            context=recent['proxy_complete']
            if type(context) is not bool or context!=(not any(recent['proxy_missing'].values())):
                raise ValueError('Inconsistent benchmark coverage')
            # Full22 includes both endpoint minutes. No additional stock-level
            # native or prior support or quote join is identifiable.
            upper=full if context and global_pairs-1>=peer_needed else 0
            groups[label]=dict(symbols=n,continuous22=full,endpoint_pairs=pair,
                benchmark_complete=context,global_peer_required=peer_needed,
                global_peer_pairs=global_pairs,price_context_upper_bound=upper,
                all_inputs_complete_lower_bound=0,all_inputs_complete_upper_bound=upper,
                reason='Individual prior/native/quote overlap unobserved; no complete-decision count')
        out[feed]=dict(status='ok',groups=groups)
    return dict(session=report['session'],through=report['through'],status=report['status'],feeds=out,
                interpretation='Bounds only; never combine delayed matched bars with later live quotes')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('files',nargs='+',type=Path);p.add_argument('--prior-comparison',action='store_true')
    args=p.parse_args()
    load=lambda f:json.loads(f.read_text())
    if args.prior_comparison:
        if len(args.files)!=2:raise ValueError('Need chronological frozen pair')
        result=next_session(*map(load,args.files))
    else:
        result=[aggregate(load(f)) for f in args.files]
    print(json.dumps(result,indent=2))
