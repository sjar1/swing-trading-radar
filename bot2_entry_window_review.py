"""Offline validation of full-window aggregate Bot 2 data-confidence diagnostics.

One matched cutoff per day. Never aggregate overlapping cumulative snapshots,
pool partials as closed sessions, or infer quote availability or profitability.
No raw rows, networking, strategy or order calls.
"""
import argparse
from collections import Counter
from datetime import date,timedelta
import json
import re
from pathlib import Path

from bot2_data_confidence import FEEDS,PROXIES,timestamp

M=timedelta(minutes=1)
REASONS={'minute_gap','native_volume_missing','prior_volume_unavailable',
         'prior_volume_incomplete','benchmark_gap','peer_coverage'}
GROUP_FIELDS=('slots','strict_prequote_complete','multiple_missing_inputs',
              'prior_unavailable','price_native_market_peer_complete',
              'only_dia_gap_native_pair_headroom')
MARKET_FIELDS={'strict_four_complete','only_dia_missing','other_proxy_missing',
               'only_dia_missing_native_pair_available','matched_advancing_count_agree',
               'matched_advancing_count_disagree','matched_advancing_count_unknown'}
PROXY_FIELDS={'required_minutes_missing','valid_minute_direction','valid_native_direction',
              'native_pair_minute_pair_missing','both_pairs_missing','minute_pair_native_pair_missing',
              'matched_direction_agree','matched_direction_disagree','matched_exact_closes',
              'matched_close_difference'}


def count(v,n):
    return type(v) is int and 0<=v<=n


def counters(d,allowed,n):
    if set(d)-allowed or any(not count(v,n) for v in d.values()):
        raise ValueError('Invalid count or unknown diagnostic field')
    return Counter(d)


def group(g,n,decisions,feed,market):
    total=n*decisions
    if g['symbols']!=n or g['slots']!=total or any(not count(g[k],total) for k in GROUP_FIELDS):
        raise ValueError('Invalid symbol-decision denominators')
    missing=counters(g['missing_input_slots'],REASONS,total)
    sole=counters(g['sole_missing_input_slots'],REASONS,total)
    strict=g['strict_prequote_complete'];multi=g['multiple_missing_inputs']
    if (strict+sum(sole.values())+multi!=total or
        any(sole[k]>missing[k] or missing[k]>sole[k]+multi for k in REASONS) or
        sum(missing.values())<sum(sole.values())+2*multi):
        raise ValueError('Missing-input partition mismatch')
    if (g['prior_unavailable']!=missing['prior_volume_unavailable'] or
        missing['benchmark_gap']!=n*(decisions-market['strict_four_complete']) or
        not strict<=g['price_native_market_peer_complete']<=total or
        g['only_dia_gap_native_pair_headroom']>min(sole['benchmark_gap'],
            n*market['only_dia_missing_native_pair_available'])):
        raise ValueError('Structural gate mismatch')
    if feed=='sip':
        if missing['prior_volume_unavailable']!=total or missing['prior_volume_incomplete'] or strict or g['only_dia_gap_native_pair_headroom']:
            raise ValueError('SIP prior unavailable cannot be relaxed')
        if g['price_native_market_peer_complete']!=sole['prior_volume_unavailable']:
            raise ValueError('SIP diagnostic count mismatch')
    else:
        if missing['prior_volume_unavailable']:
            raise ValueError('IEX prior unavailable unexpectedly')
        if g['price_native_market_peer_complete']!=strict+sole['prior_volume_incomplete']:
            raise ValueError('IEX diagnostic count mismatch')
    if 'missing_input_patterns' in g:
        patterns=g['missing_input_patterns']
        if not isinstance(patterns,dict):raise ValueError('Invalid missing-input patterns')
        pm=Counter();ps=Counter();pstrict=pmulti=0
        for key,value in patterns.items():
            reasons=[] if key=='-' else key.split('|')
            if (not count(value,total) or value==0 or reasons!=sorted(set(reasons))
                    or set(reasons)-REASONS or not reasons and key!='-'):
                raise ValueError('Invalid missing-input pattern')
            if not reasons:pstrict+=value
            elif len(reasons)==1:ps[reasons[0]]+=value
            else:pmulti+=value
            for reason in reasons:pm[reason]+=value
        if (pm!=missing or ps!=sole or pstrict!=strict or pmulti!=multi):
            raise ValueError('Missing-input patterns disagree with margins')
    return g


def validate(report,feed):
    raw=report['feeds'].get(feed,{})
    quality=raw.get('quality',{})
    a=quality.get('entry_window_audit',{})
    if raw.get('status')!='ok' or a.get('status')!='ok':
        return None
    row=a['data']
    digest=report.get('snapshot_id')
    if not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest) or row.get('snapshot_id')!=digest:
        raise ValueError('Frozen snapshot digest mismatch')
    if (row.get('schema_version')!=1 or row['feed']!=feed or row['session']!=report['session'] or row['status']!=report['status']
            or timestamp(row['through'])!=timestamp(report['through'])):
        raise ValueError('Incorrect feed/window identity')
    qc=quality['quality_cohort']['expected_minutes']
    if type(qc) is not int or qc<26*25 or qc%26:
        raise ValueError('Invalid cohort minute denominator')
    minutes=qc//26;universe_minutes=quality['expected_minutes']
    if type(universe_minutes) is not int or universe_minutes%minutes:
        raise ValueError('Invalid universe minute denominator')
    n=universe_minutes//minutes
    if not 300<=n<=500 or minutes%5 or minutes>420:
        raise ValueError('Unexpected frozen population/window')
    d=row['entry_decisions'];possible=max(0,minutes//5-4)
    if not count(d,possible):
        raise ValueError('Invalid number of completed entry boundaries')
    if report['status']=='closed':
        # Closed artifact implies complete session length from exact denominator.
        expected=len(range(25,min(minutes-45,345),5))
        if d!=expected:raise ValueError('Closed entry window is incomplete')
    market=counters(row['benchmark_windows'],MARKET_FIELDS,d)
    if (market['strict_four_complete']+market['only_dia_missing']+market['other_proxy_missing']!=d or
        market['only_dia_missing_native_pair_available']>market['only_dia_missing'] or
        market['matched_advancing_count_agree']+market['matched_advancing_count_disagree']+
        market['matched_advancing_count_unknown']!=d):
        raise ValueError('Benchmark window partition mismatch')
    if set(row['proxies'])!=set(PROXIES):
        raise ValueError('Missing benchmark')
    for symbol,proxy in row['proxies'].items():
        p=dict(proxy);missing=p.pop('required_minutes_missing',0)
        if not count(missing,d*(16 if symbol=='SPY' else 2)):
            raise ValueError('Invalid endpoint count')
        p=counters(p,PROXY_FIELDS-{'required_minutes_missing'},d)
        matched=p['matched_direction_agree']+p['matched_direction_disagree']
        if (matched+p['native_pair_minute_pair_missing']+p['both_pairs_missing']+p['minute_pair_native_pair_missing']!=d or
            matched!=p['matched_exact_closes']+p['matched_close_difference'] or
            p['matched_direction_disagree']>p['matched_close_difference'] or
            p['valid_minute_direction']!=matched+p['minute_pair_native_pair_missing'] or
            p['valid_native_direction']!=matched+p['native_pair_minute_pair_missing']):
            raise ValueError('Benchmark pair partition mismatch')
    if set(row['groups'])!={'universe','quality_cohort'}:
        raise ValueError('Invalid group')
    u=group(row['groups']['universe'],n,d,feed,market)
    c=group(row['groups']['quality_cohort'],26,d,feed,market)
    for k in GROUP_FIELDS:
        if c[k]>u[k]:raise ValueError('Cohort must be a subset')
    for k in ('missing_input_slots','sole_missing_input_slots'):
        if any(v>u[k].get(reason,0) for reason,v in c[k].items()):
            raise ValueError('Cohort reason count exceeds universe')
    if ('missing_input_patterns' in c)!=('missing_input_patterns' in u):
        raise ValueError('Missing-input pattern availability differs')
    if 'missing_input_patterns' in c and any(
            v>u['missing_input_patterns'].get(k,0) for k,v in c['missing_input_patterns'].items()):
        raise ValueError('Cohort pattern exceeds universe')
    return row


def review(reports,expected):
    if not expected or expected!=sorted(set(expected)):
        raise ValueError('Explicit chronological unique session dates required')
    for day in expected:
        if date.fromisoformat(day).isoformat()!=day:raise ValueError('Invalid date')
    cohorts={};digests={};pairs={};conflicts=set();available=Counter();unavailable=Counter()
    for r in reports:
        day=r['session']
        if (day not in expected or r['mode']!='PAPER_DRY_RUN' or r['orders_submitted']!=0
                or r['raw_retention']!='temporary_runner_only'):
            raise ValueError('Unexpected or non-dry-run capture')
        names=r['quality_cohort']['symbols']
        if len(names)!=26 or len(set(names))!=26:
            raise ValueError('Expected fixed 26-stock cohort')
        if day in cohorts and cohorts[day]!=names:
            raise ValueError('Same-day cohort changed')
        cohorts[day]=names
        if r['status']=='waiting_for_matched_feed':
            unavailable[day]+=1;continue
        if r['status'] not in ('partial','closed') or timestamp(r['through']).date().isoformat()!=day:
            raise ValueError('Invalid capture status/cutoff')
        rows={feed:validate(r,feed) for feed in FEEDS}
        if any(v is None for v in rows.values()):
            unavailable[day]+=1;continue
        digest=r['snapshot_id']
        if day in digests and digests[day]!=digest:
            raise ValueError('Same-day frozen snapshot changed')
        digests[day]=digest
        available[day]+=1
        a,b=(rows[f] for f in FEEDS)
        if a['entry_decisions']!=b['entry_decisions'] or any(
            a['groups'][g]['slots']!=b['groups'][g]['slots'] for g in a['groups']):
            raise ValueError('Unmatched feed denominators')
        key=(day,timestamp(a['through']))
        if key in pairs and pairs[key]!=rows:conflicts.add(key)
        pairs[key]=rows
    results={};closed=[]
    for day in expected:
        keys=[k for k in pairs if k[0]==day and k not in conflicts]
        if not keys:
            results[day]=dict(status='unavailable',matched_captures=available[day],
                unavailable_captures=unavailable[day],conflicting_cutoffs=sum(k[0]==day for k in conflicts))
            continue
        # Do not silently claim the most recent conflicting cutoff is valid.
        key=max(keys);rows=pairs[key];a,b=(rows[f] for f in FEEDS)
        if a['status']=='closed':closed.append(day)
        results[day]=dict(status=a['status'],through=a['through'],entry_decisions=a['entry_decisions'],
            matched_captures=available[day],unavailable_captures=unavailable[day],
            unique_nonconflicting_cutoffs=len(keys),conflicting_cutoffs=sum(k[0]==day for k in conflicts),
            feeds=rows,matched_structural_difference={g:
              b['groups'][g]['price_native_market_peer_complete']-a['groups'][g]['price_native_market_peer_complete']
              for g in a['groups']})
    pooled=None
    if closed:
        pooled={}
        for feed in FEEDS:
            rows=[results[d]['feeds'][feed] for d in closed]
            groups={}
            for label in ('universe','quality_cohort'):
                gs=[r['groups'][label] for r in rows]
                groups[label]={k:sum(g[k] for g in gs) for k in GROUP_FIELDS}
                for k in ('missing_input_slots','sole_missing_input_slots'):
                    groups[label][k]=dict(sum((Counter(g[k]) for g in gs),Counter()))
            pooled[feed]=dict(entry_decisions=sum(r['entry_decisions'] for r in rows),groups=groups,
                benchmark_windows=dict(sum((Counter(r['benchmark_windows']) for r in rows),Counter())),
                proxies={s:dict(sum((Counter(r['proxies'][s]) for r in rows),Counter())) for s in PROXIES})
    return dict(sessions=results,matched_closed_sessions=closed,
                missing_closed_sessions=sorted(set(expected)-set(closed)),pooled_closed=pooled,
                interpretation='One matched nonconflicting cutoff per day; partials separate. Structural coverage difference excludes prior and quotes, not a trade or execution gain.')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--expected',nargs='+',required=True)
    p.add_argument('--reports',nargs='+',required=True,type=Path)
    a=p.parse_args()
    print(json.dumps(review([json.loads(f.read_text()) for f in a.reports],a.expected),indent=2))
