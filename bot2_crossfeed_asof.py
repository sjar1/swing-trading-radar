"""Offline, aggregate-only cross-feed alignment and technical-input audit.

Inputs are *normalized in-memory observations*, not provider payloads. Adapters
must preserve actual receipt/revision timestamps, source and units. No raw
receipts are persisted; old aggregate ZIPs cannot populate these inputs.
Neither a post-close revision nor cross-feed agreement proves finality, live
execution eligibility, national NBBO or profitability. No feed merging.
"""
from collections import Counter, defaultdict
from datetime import timedelta, timezone
from math import ceil, isfinite

from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import BENCHMARKS, NY, code

M = timedelta(minutes=1)
SOURCES = ('iex', 'sip', 'moomoo_rt', 'moomoo_kline')
LABELS = {s: ('open',) if s in ('iex', 'sip') else ('open', 'close') for s in SOURCES}
PRICE_TOL = 0.0001  # fixed absolute dollars, diagnostic only
DELAYS = (0, 2, 5)  # seconds after the fixed decision boundary; no next-minute information
MAX_OBSERVATIONS = 300000


def _dt(x):
    return timestamp(x).astimezone(timezone.utc)


def _positive(x):
    return type(x) in (int, float) and isfinite(x) and x > 0


def _names(names):
    if not isinstance(names, (tuple, list)) or not 1 <= len(names) <= 500 or len(set(names)) != len(names):
        raise ValueError('invalid frozen roster')
    for s in names:
        code(s)
    return tuple(names)


def _window(opening, closing, audit_at, decisions):
    o, c, a = map(_dt, (opening, closing, audit_at))
    if (c-o != 390*M or o.astimezone(NY).hour != 9 or o.astimezone(NY).minute != 30
            or any(x.second or x.microsecond for x in (o,c)) or o.astimezone(NY).weekday() >= 5
            or not o < a <= c+timedelta(days=1)):
        raise ValueError('require bounded regular session')
    ds = tuple(map(_dt, decisions))
    if (not 1 <= len(ds) <= 78 or tuple(sorted(set(ds))) != ds
            or any(not o < d <= min(a,c) or (d-o) % (5*M) for d in ds)):
        raise ValueError('require ordered five-minute cutoffs')
    return o,c,a,ds


def _values(row):
    """Price and volume validity independent; no cumulative/lot guessed units."""
    p = tuple(row.get(k) for k in ('o','h','l','c'))
    if not all(map(_positive,p)) or not p[2] <= min(p[0],p[3]) <= max(p[0],p[3]) <= p[1]:
        return None, None
    v = row.get('v')
    return p, v if row.get('volume_unit') == 'shares_per_minute' and _positive(v) else None


def _index(records, names, o,c,a):
    if not isinstance(records,(tuple,list)) or len(records) > MAX_OBSERVATIONS:
        raise ValueError('unbounded observations')
    idx = defaultdict(list)
    counts = Counter()
    for r in records:
        if not isinstance(r,dict) or r.get('source') not in SOURCES or r.get('symbol') not in names:
            raise ValueError('unexpected observation scope')
        try:
            label, revision, receipt = map(_dt, (r['label'], r['revision_at'], r['received_at']))
        except (ValueError,TypeError,KeyError,OverflowError):
            # Missing timing cannot be located safely; make whole audit invalid.
            raise ValueError('malformed observation timestamp') from None
        if (label.second or label.microsecond or not o <= label <= c or
                not o <= revision <= receipt or not o <= receipt <= c+timedelta(days=1)):
            raise ValueError('invalid timestamp lineage')
        if receipt >= a:
            counts['not_known_at_audit_cutoff'] += 1
            continue
        # Retain conflicting and invalid corrections, not just valid rows.
        idx[r['source'],r['symbol'],label].append((revision,receipt,_values(r)))
        counts['in_window_receipts'] += 1
    return idx, dict(counts)


def _at(idx, source, sym, start, mode, cutoff):
    end = start + M
    label = start if mode == 'open' else end
    known = [x for x in idx.get((source,sym,label),()) if x[1] < cutoff]
    if not known:
        return 'missing_asof', None, None
    latest = max(x[0] for x in known)
    # Same source revision with conflicting visible values is not resolved
    # by order of arrival. Delayed old revisions cannot overwrite newer ones.
    values = {x[2] for x in known if x[0] == latest}
    if len(values) != 1:
        return 'conflicting_revision', None, None
    if latest < end:
        return 'no_post_close_revision', None, None
    p,v = next(iter(values))
    if p is None:
        return 'invalid_latest_price', None, None
    return ('price_and_volume' if v is not None else 'price_only'),p,v


def _series(idx,source,sym,mode,o,cutoff,n):
    return [_at(idx,source,sym,o+j*M,mode,cutoff) for j in range(n)]


def _support(rows):
    """Input availability only, not actual calculations or approved gates."""
    p = [r[1] is not None for r in rows]
    v = [r[2] is not None for r in rows]
    return dict(
        minute_price_count=sum(p), minute_volume_count=sum(v),
        recent22_price=len(rows)>=22 and all(p[-22:]),
        recent22_price_volume=len(rows)>=22 and all(p[-22:]) and all(v[-22:]),
        opening_to_decision_price=len(rows)>=22 and all(p),
        opening_to_decision_price_volume=len(rows)>=22 and all(p) and all(v),
        latest5_price_volume=len(rows)>=5 and all(p[-5:]) and all(v[-5:]),
    )


def _direction_bounds(rows, names):
    """Exact same-source endpoint membership; never fill missing directions.

    Full-roster bounds assume every unknown direction may be up or not up.
    This is not the strategy's market regime or trading-admission decision.
    """
    signs=Counter()
    for sym in names:
        rr=rows[sym]
        if len(rr)<16 or rr[-16][1] is None or rr[-1][1] is None:
            signs['missing']+=1
        else:
            start,end=rr[-16][1][3],rr[-1][1][3]
            signs['up' if end>start else 'down' if end<start else 'flat']+=1
    n=len(names); paired=n-signs['missing']
    return dict(expected=n,paired_endpoints=paired,
        up=signs['up'],down=signs['down'],flat=signs['flat'],missing=signs['missing'],
        up_fraction_lower=signs['up']/n,up_fraction_upper=(signs['up']+signs['missing'])/n)


def _peer_headroom(bounds):
    n=bounds['expected'];paired=bounds['paired_endpoints']
    needed=max(5,ceil(.75*(n-1)))
    # Candidate with its own endpoints removes itself from the peer count.
    without_self=paired-1
    return dict(expected_peers=n-1,required_peers=needed,
        candidates_with_paired_endpoints_and_peer_count=paired if without_self>=needed else 0,
        candidates_without_endpoints_but_peer_count=n-paired if paired>=needed else 0,
        diagnostic_only=True)


def _compare(a,b,compare_volume=False):
    counts=Counter()
    for (_,p,v),(_,q,w) in zip(a,b,strict=True):
        if p is None and q is None:
            counts['both_price_missing']+=1
        elif p is None:
            counts['right_only_price']+=1
        elif q is None:
            counts['left_only_price']+=1
        else:
            counts['matched_price']+=1
            if all(abs(x-y)<=PRICE_TOL for x,y in zip(p,q)):
                counts['ohlc_agree']+=1
            if abs(p[3]-q[3])<=PRICE_TOL:
                counts['close_agree']+=1
            if compare_volume:
                if v is not None and w is not None:
                    counts['matched_normalized_volume']+=1
                    counts['normalized_volume_equal']+=int(v==w)
                else:
                    counts['volume_unavailable']+=1
    return counts


def review(records, roster, cohort, opening, closing, audit_at, decisions):
    """Matched later audit plus genuinely pre-cutoff input opportunities.

    The caller must independently validate frozen rosters and receipt provenance.
    Supplying a synthetic/completed receipt does not establish time-label semantics.
    Only exact same-source, same-label histories appear in technical support.
    Delayed SIP remains retrospective. Different sources' volumes never combine.
    """
    names=_names(roster); quality=_names(cohort)
    if set(names)&set(BENCHMARKS) or not set(quality)<=set(names) or len(quality)>26:
        raise ValueError('invalid quality cohort or benchmark overlap')
    o,c,a,ds=_window(opening,closing,audit_at,decisions)
    symbols=names+BENCHMARKS
    idx,timing=_index(records,set(symbols),o,c,a)
    groups={'universe':names,'quality':quality,'benchmarks':BENCHMARKS}
    keys=[(s,m) for s in SOURCES for m in LABELS[s]]
    n=int((min(a,c)-o)//M)
    # Latest records at actual audit time; past technical cutoffs are distinct.
    retrospective={(s,m):{x:_series(idx,s,x,m,o,a,n) for x in symbols}
                   for s,m in keys}
    pairs=[(('moomoo_rt',r),('moomoo_kline',k)) for r in LABELS['moomoo_rt'] for k in LABELS['moomoo_kline']]
    pairs += [((base,'open'),(s,m)) for base in ('iex','sip') for s,m in keys if s.startswith('moomoo')]
    pairs += [(('iex','open'),('sip','open'))]
    matches={}
    for left,right in pairs:
        same_provider=left[0].startswith('moomoo') and right[0].startswith('moomoo')
        key='/'.join(left)+'__'+'/'.join(right)
        matches[key]={}
        for g,g_names in groups.items():
            cnt=Counter()
            for x in g_names:
                cnt.update(_compare(retrospective[left][x],retrospective[right][x],same_provider))
            missing=cnt['both_price_missing']+cnt['left_only_price']+cnt['right_only_price']
            expected=n*len(g_names)
            if cnt['matched_price']+missing!=expected:
                raise AssertionError('incomplete reconciliation partition')
            matches[key][g]={'expected':expected,**{k:cnt[k] for k in ('matched_price','both_price_missing',
                'left_only_price','right_only_price','close_agree','ohlc_agree')},
                'normalized_volume_comparison':
                    {k:cnt[k] for k in ('matched_normalized_volume','normalized_volume_equal','volume_unavailable')}
                    if same_provider else None}
    entries=[]
    for d in ds:
        nd=int((d-o)//M)
        by_delay={}
        for lag in DELAYS:
            cutoff=d+timedelta(seconds=lag)
            if cutoff>min(a,c):
                by_delay[str(lag)]={'status':'unavailable_cutoff_not_observed','cutoff':cutoff.isoformat()}
                continue
            per={}
            for s,m in keys:
                rows={x:_series(idx,s,x,m,o,cutoff,nd) for x in symbols}
                summary={}
                for g,g_names in groups.items():
                    totals=Counter(); reasons=Counter(); later_only=0
                    for x in g_names:
                        totals.update(_support(rows[x]))
                        reasons.update(r[0] for r in rows[x])
                        later_only += sum(r[1] is None and q[1] is not None
                            for r,q in zip(rows[x],retrospective[s,m][x][:nd],strict=True))
                    direction=_direction_bounds(rows,g_names)
                    summary[g]={'expected_symbol_minutes':nd*len(g_names),'symbols':len(g_names),
                        'input_opportunities':dict(totals),'minute_status':dict(reasons),
                        'later_only_price_minutes':later_only,'same_source_15m_direction_bounds':direction}
                    if g=='universe':
                        summary[g]['full_roster_peer_headroom']=_peer_headroom(direction)
                per[s+'/'+m]=summary
            by_delay[str(lag)]={'status':'diagnostic_only','cutoff':cutoff.isoformat(),'sources':per}
        entries.append({'decision_boundary':d.isoformat(),'cutoff':d.isoformat(),
                        'sources':by_delay['0']['sources'],
                        'later_cutoff_sensitivity':{k:v for k,v in by_delay.items() if k!='0'}})
    return dict(schema='bot2_crossfeed_asof_research_v1',timing=timing,
        retrospective_cutoff=a.isoformat(),retrospective_completed_minutes=n,
        retrospective_matches=matches,entry_input_opportunities=entries,
        comparison_price_tolerance_usd=PRICE_TOL, decision_delay_seconds=list(DELAYS),
        finality_verified=False,label_semantics_verified=False,
        delayed_sip_live_substitution=False,volume_merged=False,
        execution_admitted=False,orders_submitted=0)
