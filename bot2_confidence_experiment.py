"""Offline 24-variant paired comparison of an additional confidence veto.

Only completed same-feed IEX sessions with a pre-open frozen snapshot,
minute/native bars and explicit historical quote observations. No network,
no imputation, no production strategy changes. A missing requested quote
record makes the whole session unavailable; observed no_valid_prior remains
a genuine missing input. Replay ledger separately for each arm.
"""
from unittest.mock import patch
from collections import Counter
from datetime import date
import hashlib
import json

import bot2_data_confidence as confidence
import bot2_expansion as x
import bot2_expanded_close as audit
import bot2_timing
from bot2_matrix_review import comparison
from bot2_recovery_matrix import validate


class MissingQuoteRecord(Exception):
    pass


def compare(frozen,minute,native,quotes,feed,through):
    if feed!='iex' or frozen['feed']!=feed:
        raise ValueError('IEX prior and same-feed input required')
    cutoff=validate(frozen,native,minute)
    if confidence.timestamp(through)!=cutoff:
        raise ValueError('Only a complete session may be evaluated')
    confidence.cohort.validate(frozen)
    for key,record in quotes.items():
        if not isinstance(record,(list,tuple)) or len(record)!=3:
            raise ValueError('Invalid quote record')
        s,t=key.split('/',1)
        if s not in minute or not x.parse(frozen['window']['open'])<=confidence.timestamp(t)<=cutoff:
            raise ValueError('Out-of-window quote record')
    missing=set();requested=set();blocked=set();known=set();reasons=Counter()
    day=frozen['window']['date']
    def read(s,t,f):
        if f!=feed:raise ValueError('Cross-feed quote request')
        key=s+'/'+t.isoformat()
        requested.add(key)
        if key not in quotes:
            missing.add(key)
            # Never treat an uncaptured record as an observed failed quote.
            raise MissingQuoteRecord(key)
        return tuple(quotes[key])

    # Only these exact historical pre-quotes are eligible for confidence.
    # Cache scores per decision, never access post-quotes for the gate.
    scores={}
    def gated(s,t,f):
        pre,post,status=read(s,t,f)
        if pre is None:return pre,post,status
        key=s+'/'+t.isoformat()
        known.add(key)
        if t not in scores:
            prequotes={a:quotes[a+'/'+t.isoformat()][0] for a in frozen['volumes']
                       if a+'/'+t.isoformat() in quotes}
            scores[t]=confidence.at_decision(frozen,minute,native,prequotes,t,feed,cutoff)['rows']
        if not scores[t][s]['screen_complete']:
            if key not in blocked:
                reasons.update(scores[t][s]['reasons'])
            blocked.add(key)
            return None,None,'confidence_shadow_veto'
        return pre,post,status
    def unavailable(reason):
        return dict(status='unavailable',session=day,feed=feed,reason=reason,
                    requested_quote_keys=len(requested),missing_requested_quote_keys=len(missing),
                    variants=None)
    try:
        # The timing module is a separate family, not part of these 24 arms.
        # Avoid its off-grid quote requests; no production module is changed.
        with patch.object(bot2_timing,'report',return_value={}):
            baseline=x.scan(frozen,cutoff+x.M,minute_data=minute,quote_reader=read)
            trial=x.scan(frozen,cutoff+x.M,minute_data=minute,quote_reader=gated)
    except MissingQuoteRecord:
        return unavailable('requested historical quote not captured; stopped at first missing key')
    except ValueError as e:
        if str(e)!='Insufficient market coverage':raise
        return unavailable('insufficient market coverage')
    if baseline['watch']!=trial['watch']:
        raise ValueError('Mismatched watchlist')
    a,b=audit.audit(baseline),audit.audit(trial)
    if set(a)!=audit.VARIANTS or set(b)!=audit.VARIANTS:
        raise ValueError('Expected 24 variants')
    start=x.parse(frozen['window']['open']);expected=int((cutoff-start)/x.M)+1
    names=frozen['volumes'];n=len(names)
    coverage=dict(symbols=n,expected_minute_rows=n*expected,
        observed_minute_rows=sum(len(minute[s]) for s in names),
        expected_native_rows=n*(expected//5),observed_native_rows=sum(len(native[s]) for s in names),
        watch_count=len(baseline['watch']),baseline_events=baseline['events'],trial_events=trial['events'],
        baseline_skipped=dict(baseline['skipped']),trial_skipped=dict(trial['skipped']),veto_reasons=dict(reasons))
    snapshot_id=hashlib.sha256(json.dumps(frozen,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return dict(status='closed',session=day,feed=feed,through=cutoff.isoformat(),
                snapshot_id=snapshot_id,coverage=coverage,requested_quote_keys=len(requested),missing_requested_quote_keys=0,
                known_prequote_aligned_keys=len(known),vetoed_keys=len(blocked),
                variants=comparison({day:a},{day:b}),
                paired_ledgers={'baseline':a,'trial':b},
                caveat='Exploratory shadow veto; actual historical receipt and fills unverified; no promotion')


def combine(reports,expected):
    """Explicit chronological evaluation dates; missing sessions unscored.

    Compact simulated outcome tuples are held in-process to calculate pooled
    concentration, not published as market-data records. No variant selection.
    """
    if not expected or len(expected)!=len(set(expected)):
        raise ValueError('Explicit evaluation dates required')
    for d in expected:date.fromisoformat(d)
    by_day={}
    for r in reports:
        d=r['session']
        if d not in expected or r['feed']!='iex':raise ValueError('Unexpected session or feed')
        if d in by_day and r!=by_day[d]:raise ValueError('Conflicting duplicate report')
        by_day[d]=r
    paired={d:v['paired_ledgers'] for d,v in by_day.items() if v['status']=='closed'}
    return dict(sessions={d:{k:v for k,v in by_day[d].items() if k!='paired_ledgers'} for d in sorted(by_day)},
                missing_or_unavailable=sorted(set(expected)-set(paired)),
                matched_sessions=sorted(paired),
                variants=comparison({d:paired[d]['baseline'] for d in sorted(paired)},
                                    {d:paired[d]['trial'] for d in sorted(paired)}) if paired else None,
                caveat='Paired completed sessions only; no selection or profitability from missing/empty samples')
