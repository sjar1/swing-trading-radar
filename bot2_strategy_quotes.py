"""Bounded, read-only historical quote capture for the expanded core matrix.

Plan keys from the exact existing scan, using only completed same-feed IEX
bars and frozen prior; no post-decision outcomes enter the plan.
Matched SIP requests use identical IEX-planned keys (coverage only).
No raw output; records held in the caller's temporary runner memory.
"""
from collections import Counter,defaultdict,deque
from hashlib import sha256
from datetime import timedelta
from time import monotonic,sleep
from unittest.mock import patch
from urllib.parse import urlencode
from urllib.error import HTTPError
import bot2_expansion as x
import bot2_data_confidence as confidence

M=x.M
MAX_REQUESTS_PER_FEED=30
SECONDS_PER_FEED=50
PACE=.55
OBSERVED={'ok','no_valid_prior','no_valid_update'}


def plan(frozen,minute,through):
    confidence.cohort.validate(frozen)
    if frozen['feed']!='iex':raise ValueError('IEX prior required')
    through=confidence.timestamp(through)
    close=x.parse(frozen['window']['close'])
    if not x.parse(frozen['window']['open'])<=through<close:
        raise ValueError('Invalid cutoff')
    keys=set()
    def record(symbol,stamp,feed):
        if feed!='iex':raise ValueError('Wrong planning feed')
        keys.add((symbol,stamp))
        return None,None,'quote_plan_only'
    # Same core qualification, no alternative timing requests and no network.
    import bot2_timing
    with patch.object(bot2_timing,'report',return_value={}):
        try:
            # For partial replay the logical clock must be strictly later than
            # the last completed bar but before the next minute cutoff changes.
            r=x.scan(frozen,through+M+timedelta(seconds=3),minute_data=minute,quote_reader=record)
        except ValueError as exc:
            if str(exc)!='Insufficient market coverage':raise
            return None,dict(status='unavailable',reason='insufficient_market_coverage')
    # Preserve the existing threshold-specific first-failure evidence before
    # requesting any quote. A zero-key plan is not a successful observation.
    volume_checks=sum(sum(b.get(k,0) for k in ('valid','missing_prior_volume','missing_current_volume'))
                      for b in r['volume_probe']['blocks'].values())
    thresholds={}
    for level,book in r['volume_probe']['levels'].items():
        stage=dict(book['stages'])
        if sum(stage.values())!=volume_checks:
            raise ValueError('Quote plan stage accounting mismatch')
        missing=sum(stage.get(k,0) for k in ('missing_prior_volume','missing_current_volume'))
        thresholds[level]=dict(first_failure=stage,volume_pass=volume_checks-missing-stage.get('low_volume',0),
                               prequote_keys=stage.get('quote_plan_only',0))
    if thresholds['0']['prequote_keys']!=len(keys):
        raise ValueError('Quote plan key count mismatch')
    # Deterministic chronological order; no price outcomes or quote results.
    return sorted(keys,key=lambda k:(k[1],k[0])),dict(status='ok',watch_count=len(r['watch']),
        volume_checks=volume_checks,thresholds=thresholds,
        planned_quote_keys=len(keys),skipped=dict(r['skipped']))


def quote_once(get,symbol,stamp,feed):
    params=dict(start=(stamp-timedelta(seconds=5)).isoformat(),
                end=(stamp+timedelta(seconds=2)).isoformat(),
                feed=feed,limit=10000,sort='asc')
    response=get(x.e.DATA,f'/v2/stocks/{symbol}/quotes?'+urlencode(params))
    if response.get('next_page_token'):return None,None,'truncated'
    rows=response.get('quotes')
    if rows is None:rows=[]
    if not isinstance(rows,list):raise ValueError('Invalid quote payload')
    times=[confidence.timestamp(q['t']) for q in rows]
    if times!=sorted(times):raise ValueError('Unsorted quotes')
    if any(not stamp-timedelta(seconds=5)<=t<=stamp+timedelta(seconds=2) for t in times):
        raise ValueError('Out-of-window quote')
    return x.r.split_quotes(rows,stamp)


def collect(keys,feed,records,get,*,clock=monotonic,pause=sleep,
            max_requests=MAX_REQUESTS_PER_FEED,seconds=SECONDS_PER_FEED):
    if feed not in ('iex','sip') or not 0<=max_requests<=MAX_REQUESTS_PER_FEED or not 0<=seconds<=SECONDS_PER_FEED:
        raise ValueError('Invalid capture budget')
    if len(set(keys))!=len(keys) or keys!=sorted(keys,key=lambda k:(k[1],k[0])):
        raise ValueError('Invalid planned key order')
    started=clock();counts=Counter();attempts=reused=0;stop=None
    for s,t in keys:
        key=s+'/'+t.isoformat()
        if key in records and records[key][2] in OBSERVED:
            reused+=1;continue
        if stop:continue
        if attempts>=max_requests:
            stop='request_cap';continue
        # Each existing guarded GET has a 15-second network timeout. Allow
        # that full interval within the additional per-feed wall budget.
        if clock()-started+15+PACE>seconds:
            stop='time_cap';continue
        attempts+=1
        try:
            pause(PACE)
            pre,post,status=quote_once(get,s,t,feed)
            counts[status]+=1
            records[key]=[pre,post,status]
            if status=='truncated':stop='truncated_provider_response'
        except HTTPError as e:
            counts['http_'+str(e.code)]+=1
            stop='provider_http_error' # no retries or paid fallback
        except Exception as e:
            counts['provider_'+type(e).__name__]+=1
            stop='provider_error'
    observed=Counter(records[s+'/'+t.isoformat()][2] for s,t in keys
                     if s+'/'+t.isoformat() in records and records[s+'/'+t.isoformat()][2] in OBSERVED)
    known=sum(observed.values())
    return dict(feed=feed,planned=len(keys),observed=known,uncaptured=len(keys)-known,
                requested=attempts,reused=reused,new_statuses=dict(counts),observed_statuses=dict(observed),
                stop=stop,request_cap=max_requests,wall_budget_seconds=seconds,
                complete=(known==len(keys)) if keys else None,interpretation='Provider observations only; no fill inference; unrequested keys are unknown')


def paired(keys,iex,sip):
    counts=Counter()
    for s,t in keys:
        key=s+'/'+t.isoformat()
        a=iex.get(key,[None,None,None])[2];b=sip.get(key,[None,None,None])[2]
        if a not in OBSERVED or b not in OBSERVED:counts['uncaptured_either']+=1
        else:counts['observed_both']+=1;counts['both_valid_pair']+=int(a==b=='ok')
    return dict(planned=len(keys),observed_both=counts['observed_both'],
                both_valid_pair=counts['both_valid_pair'],uncaptured_either=counts['uncaptured_either'])


def _known_keys(keys,records):
    result=set()
    for s,t in keys:
        record=records.get(s+'/'+t.isoformat())
        if record is None:
            continue
        if not isinstance(record,(list,tuple)) or len(record)!=3:
            raise ValueError('Invalid observed quote record')
        if record[2] in OBSERVED:
            result.add((s,t))
    return result


def _spread(keys):
    """Deterministic round robin over half-hour strata; no outcome ranking."""
    bins=defaultdict(list)
    for s,t in keys:
        if t.utcoffset() is None:
            raise ValueError('Require aware key timestamps')
        bucket=t.replace(minute=t.minute//30*30,second=0,microsecond=0)
        bins[bucket].append((s,t))
    ordered=[]
    queues=[deque(sorted(bins[k],key=lambda v:sha256(
                (v[0]+'/'+v[1].isoformat()).encode()).hexdigest())) for k in sorted(bins)]
    while any(queues):
        for q in queues:
            if q:ordered.append(q.popleft())
    return ordered


def plan_requests(keys,iex,sip,*,iex_budget=MAX_REQUESTS_PER_FEED,sip_budget=MAX_REQUESTS_PER_FEED):
    """Maximize theoretical matched key count under separate per-feed caps.

    Complete one-sided observations first, then common missing keys, spending
    leftover IEX budget on IEX-only coverage (required by the existing core).
    Leave unnecessary SIP-only budget unused. No actual requests. Chronological
    target lists can be supplied to the existing bounded collector separately;
    final coverage must be audited against the original COMPLETE key set.
    """
    if (type(iex_budget) is not int or type(sip_budget) is not int
            or not 0<=iex_budget<=MAX_REQUESTS_PER_FEED or not 0<=sip_budget<=MAX_REQUESTS_PER_FEED):
        raise ValueError('Invalid per-feed request cap')
    if keys!=sorted(set(keys),key=lambda v:(v[1],v[0])) or any(t.utcoffset() is None for _,t in keys):
        raise ValueError('Unique chronological aware keys required')
    universe=set(keys);a=_known_keys(keys,iex);b=_known_keys(keys,sip)
    only_iex=a-b;only_sip=b-a;neither=universe-a-b
    choose_a=set(_spread(only_sip)[:iex_budget])
    choose_b=set(_spread(only_iex)[:sip_budget])
    paired_missing=min(len(neither),iex_budget-len(choose_a),sip_budget-len(choose_b))
    common=set(_spread(neither)[:paired_missing])
    choose_a.update(common);choose_b.update(common)
    # Any leftover IEX requests can be used for the IEX-only core evidence,
    # but no cost/return can be assumed from a request.
    extras=set(_spread(universe-a-choose_a)[:iex_budget-len(choose_a)])
    choose_a.update(extras)
    # Compare original independent chronological first-uncaptured policy
    # under identical budgets; assumes requests all return observed records,
    # including no_valid_prior. Neither rule can guarantee provider success.
    old_a=set([k for k in keys if k not in a][:iex_budget]);old_b=set([k for k in keys if k not in b][:sip_budget])
    old_potential=len((a|old_a)&(b|old_b))
    potential=len((a|choose_a)&(b|choose_b))
    upper=len(a&b)+min(len(only_sip),iex_budget)+min(len(only_iex),sip_budget)+paired_missing
    if potential!=upper or potential<old_potential or len(choose_a)>iex_budget or len(choose_b)>sip_budget:
        raise ValueError('Pair optimization accounting mismatch')
    describe=lambda ks:dict(keys=len(ks),unique_symbols=len({s for s,_ in ks}),
                              unique_decisions=len({t for _,t in ks}))
    return dict(iex=sorted(choose_a,key=lambda k:(k[1],k[0])),
                sip=sorted(choose_b,key=lambda k:(k[1],k[0])),
                meta=dict(planned=len(keys),observed_both=len(a&b),observed_only_iex=len(only_iex),
                    observed_only_sip=len(only_sip),observed_neither=len(neither),
                    existing_iex=len(a),existing_sip=len(b),
                    requested_target_iex=describe(choose_a),requested_target_sip=describe(choose_b),
                    old_potential_matched=old_potential,potential_matched=potential,
                    potential_incremental_matched=potential-old_potential,
                    potential_unobserved_either=len(keys)-potential,
                    potential_iex_complete=(len(a|choose_a)==len(keys)) if keys else None,
                    potential_both_complete=(potential==len(keys)) if keys else None,
                    caveat='Capacity projection only, not observed quotes, fills or profitability. Actual provider failure/time caps can reduce results.'))

