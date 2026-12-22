"""Audit aggregate shadow confidence without inferring trades, fills or prices.

Repeated cumulative captures are not independent observations. Conflicting
observations at one feed/day/decision stay unresolved. Match feeds only on
the exact decision timestamp; do not count unknown as agreement.
"""
from collections import Counter
from datetime import date
from pathlib import Path
from math import ceil
import argparse
import json
from bot2_data_confidence import FEEDS, PROXIES, timestamp

BUCKETS={'unobserved','0','1_to_79','80_to_99','100'}
REASONS={'minute_gap','native_volume_missing','prior_volume_unavailable','prior_volume_incomplete',
         'benchmark_gap','peer_coverage','quote_unavailable','quote_not_sampled','quote_invalid',
         'quote_not_prior','quote_stale'}
LIMITS={'SPY':16,'QQQ':2,'IWM':2,'DIA':2}


def count(x,n):
    return type(x) is int and 0<=x<=n


def group(g,n,feed):
    if g['symbols']!=n or not count(g['complete'],n) or not count(g['known_quote'],n):
        raise ValueError('Invalid group counts')
    buckets=g['index_buckets'];reasons=g['reasons']
    if (set(buckets)-BUCKETS or set(reasons)-REASONS or
        any(not count(v,n) for v in list(buckets.values())+list(reasons.values())) or
        sum(buckets.values())!=n):
        raise ValueError('Invalid bucket/reason counts')
    qmissing=reasons.get('quote_unavailable',0)+reasons.get('quote_not_sampled',0)
    if g['known_quote']+qmissing!=n:
        raise ValueError('Quote denominator mismatch')
    if (g['complete']>min(g['known_quote'],buckets.get('100',0)) or
        any(v>n-g['complete'] for v in reasons.values()) or
        sum(reasons.values())<n-g['complete']):
        raise ValueError('Completeness inconsistent with measured reasons')
    if feed=='sip' and (buckets.get('unobserved',0)!=n or g['complete'] or
                        reasons.get('prior_volume_unavailable',0)!=n):
        raise ValueError('SIP prior must remain unobserved in this version')
    if feed=='iex' and buckets.get('unobserved',0)!=qmissing:
        raise ValueError('Unexpected null IEX index')
    return g


def decision(row,feed,day,through,n):
    t=timestamp(row['decision'])
    if t.date().isoformat()!=day or t>through or t.minute%5 or t.second or t.microsecond:
        raise ValueError('Invalid decision timestamp')
    gaps=row['benchmark_missing']
    if set(gaps)!=set(PROXIES) or any(not count(v,LIMITS[k]) for k,v in gaps.items()):
        raise ValueError('Invalid benchmark counts')
    if row['expected_peer_count']!=max(5,ceil(.75*(n-1))):
        raise ValueError('Invalid peer requirement')
    groups=row['groups']
    if set(groups)!={'universe','quality_cohort'}:
        raise ValueError('Missing confidence group')
    u=group(groups['universe'],n,feed);c=group(groups['quality_cohort'],26,feed)
    for k in ('complete','known_quote'):
        if c[k]>u[k]:raise ValueError('Cohort must be subset')
    for k in ('index_buckets','reasons'):
        if any(v>u[k].get(a,0) for a,v in c[k].items()):
            raise ValueError('Cohort must be subset')
    if any(gaps.values()) and any(g['complete'] or g['reasons'].get('benchmark_gap',0)!=g['symbols'] for g in (u,c)):
        raise ValueError('Missing benchmark must block all')
    ctx=row['benchmark_context']
    a,b,agree=(ctx[k] for k in ('three_all_advancing','four_all_advancing','agreement'))
    if (any(v is not None and type(v) is not bool for v in (a,b,agree)) or
        not count(ctx['missing_endpoints'],4) or
        agree!=(None if a is None or b is None else a==b) or
        (b is True and a is not True) or
        (ctx['missing_endpoints']==0)!=(b is not None)):
        raise ValueError('Invalid sign agreement')
    return t,row


def review(reports,expected):
    if not expected or len(set(expected))!=len(expected):
        raise ValueError('Explicit unique expected dates required')
    for day in expected:date.fromisoformat(day)
    observations={};conflicts=set();cohorts={};closed=set();capture_counts=Counter()
    unavailable=Counter()
    for r in reports:
        day=r['session']
        if day not in expected or r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0 or r['raw_retention']!='temporary_runner_only':
            raise ValueError('Wrong session or non-dry run')
        names=r['quality_cohort']['symbols']
        if len(names)!=26 or len(set(names))!=26:raise ValueError('Invalid cohort')
        if day in cohorts and cohorts[day]!=names:raise ValueError('Changed same-day cohort')
        cohorts[day]=names
        if r['status'] not in ('partial','closed','waiting_for_matched_feed'):
            raise ValueError('Unknown capture status')
        capture_counts[day]+=1
        if r['status']=='waiting_for_matched_feed':
            for f in FEEDS:unavailable[day,f]+=1
            continue
        through=timestamp(r['through'])
        if through.date().isoformat()!=day:raise ValueError('Invalid cutoff')
        if r['status']=='closed':closed.add(day)
        for feed in FEEDS:
            q=r['feeds'].get(feed,{})
            sh=q.get('quality',{}).get('confidence_shadow',{})
            if q.get('status')!='ok' or sh.get('status')!='ok':
                unavailable[day,feed]+=1;continue
            data=sh['data'];qual=q['quality']
            if data['feed']!=feed or timestamp(data['source_through'])!=through:
                raise ValueError('Wrong feed or cutoff')
            cohort_minutes=qual['quality_cohort']['expected_minutes']
            if type(cohort_minutes) is not int or cohort_minutes<26 or cohort_minutes%26:
                raise ValueError('Invalid cohort minutes')
            minutes=cohort_minutes//26
            n=qual['expected_minutes']//minutes
            if n!=500 or qual['expected_minutes']!=n*minutes or qual['quality_cohort']['expected_minutes']!=26*minutes:
                raise ValueError('Wrong population')
            if not data['decisions']:unavailable[day,feed]+=1
            seen=set()
            for row in data['decisions']:
                t,row=decision(row,feed,day,through,n)
                if t in seen:raise ValueError('Duplicate decision in capture')
                seen.add(t);key=(day,feed,t)
                if key in observations and observations[key]!=row:conflicts.add(key)
                observations[key]=row
    results={}
    for day in sorted(expected):
        per_feed={}
        for feed in FEEDS:
            rows=[v for k,v in observations.items() if k[:2]==(day,feed) and k not in conflicts]
            ctx=[v['benchmark_context'] for v in rows]
            g=[v['groups']['quality_cohort'] for v in rows]
            per_feed[feed]=dict(unique_decisions=len(rows),conflicting_decisions=sum(k[:2]==(day,feed) for k in conflicts),
                unavailable_captures=unavailable[day,feed],cohort_slots=26*len(g),
                complete=sum(v['complete'] for v in g),known_quote=sum(v['known_quote'] for v in g),
                comparable=sum(v['agreement'] is not None for v in ctx),
                agree=sum(v['agreement'] is True for v in ctx),disagree=sum(v['agreement'] is False for v in ctx),
                unknown=sum(v['agreement'] is None for v in ctx),
                reasons=dict(sum((Counter(v['reasons']) for v in g),Counter())))
        pairs=[]
        for k,v in observations.items():
            if k[0]!=day or k[1]!='iex' or k in conflicts:continue
            other=(day,'sip',k[2])
            if other in observations and other not in conflicts:pairs.append((v,observations[other]))
        matched={}
        for field in ('three_all_advancing','four_all_advancing'):
            a=[(x['benchmark_context'][field],y['benchmark_context'][field]) for x,y in pairs]
            comparable=[(x,y) for x,y in a if x is not None and y is not None]
            matched[field]=dict(comparable=len(comparable),agree=sum(x==y for x,y in comparable),
                                disagree=sum(x!=y for x,y in comparable),unknown=len(a)-len(comparable))
        results[day]=dict(captures=capture_counts[day],closed_capture=day in closed,
                          feeds=per_feed,matched_decisions=len(pairs),cross_feed=matched)
    return dict(sessions=results,missing_sessions=sorted(set(expected)-set(cohorts)),
                missing_closed_sessions=sorted(set(expected)-closed),
                interpretation='Aggregate coverage and sign comparisons only; no symbol/trade join; repeated decisions deduplicated; conflicting decisions excluded')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected',nargs='+',required=True);p.add_argument('--reports',nargs='+',type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(review([json.loads(f.read_text()) for f in a.reports],a.expected),indent=2))
