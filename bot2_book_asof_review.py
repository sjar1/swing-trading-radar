"""Offline Moomoo explicit-venue book and transport continuity diagnostics.

No quote synthesis, national NBBO, trading admission, reconnect or live calls.
Intervals are independently attested uninterrupted subscribed transport spans;
do not infer connectivity from a sparse stream or claim a missing interval is
healthy. Each new interval starts empty, even if its predecessor had a book.
"""
from collections import Counter,defaultdict
from datetime import timedelta
from bot2_crossfeed_asof import _dt
from bot2_moomoo_readonly import code, _ms, BENCHMARKS
from bot2_moomoo_stream_review import _book, VENUES, MAX_FRAMES

AGES=(1,2,5)


def review_books(symbols, frames, intervals, decisions):
    if (not isinstance(symbols,(tuple,list)) or len(set(symbols))!=len(symbols) or
            not 4<=len(symbols)<=30 or not set(BENCHMARKS)<=set(symbols)):
        raise ValueError('require bounded benchmark/book roster')
    requested={code(s):s for s in symbols}
    if not isinstance(intervals,(tuple,list)) or len(intervals)>20:
        raise ValueError('unbounded transport intervals')
    spans=[]
    for raw in intervals:
        if not isinstance(raw,(tuple,list)) or len(raw)!=2:
            raise ValueError('malformed transport interval')
        s,e=map(_dt,raw)
        if not s<e or (spans and s<spans[-1][1]) or e-s>timedelta(hours=7):
            raise ValueError('ambiguous transport interval')
        spans.append((s,e))
    ds=list(map(_dt,decisions))
    if not 1<=len(ds)<=100 or ds!=sorted(set(ds)) or ds[-1]-ds[0]>timedelta(hours=7):
        raise ValueError('invalid decision times')
    if not isinstance(frames,(tuple,list)) or len(frames)>MAX_FRAMES:
        raise ValueError('unbounded frames')
    idx=defaultdict(list);census=Counter();last=None
    for r in frames:
        received=_dt(r['received_at'])
        if last is not None and received<last:
            raise ValueError('nonmonotonic receive times')
        last=received;f=r.get('frame')
        if not isinstance(f,dict):
            raise ValueError('malformed stream receipt')
        if f.get('type')!='ORDER_BOOK':
            census['other_frame']+=1;continue
        if f.get('symbol') not in requested or not isinstance(f.get('data'),dict):
            raise ValueError('foreign or malformed book frame')
        seg=next((i for i,(s,e) in enumerate(spans) if s<=received<e),None)
        if seg is None:
            census['outside_attested_transport']+=1;continue
        sent=_ms(f.get('timestamp'))
        if sent is None or sent>received:
            raise ValueError('invalid book send time')
        venue,item=_book(f['data'])
        if venue is None:
            census['unknown_venue']+=1;continue
        # A newly connected session cannot gain freshness from a replayed old
        # exchange time or a server message from the previous connection.
        if not isinstance(item,tuple) or not spans[seg][0]<=item[0]<=sent<=received:
            item=None
        idx[seg,requested[f['symbol']],venue].append((sent,received,item))
        census['explicit_venue_frames']+=1
    results=[]
    for d in ds:
        seg=next((i for i,(s,e) in enumerate(spans) if s<d<e),None)
        counts=Counter();support={str(age):0 for age in AGES};both5=0
        for sym in symbols:
            if seg is None:
                counts['transport_not_attested']+=1;continue
            ages=[];reason=Counter()
            for venue in VENUES:
                vals=[r for r in idx[seg,sym,venue] if r[1]<d]
                if not vals:
                    reason['missing_explicit_venue']+=1;continue
                latest=max(x[0] for x in vals)
                items={x[2] for x in vals if x[0]==latest}
                if len(items)!=1 or None in items:
                    reason['invalid_or_conflicting_latest']+=1;continue
                item=next(iter(items))
                age=(d-item[0]).total_seconds()
                if not 0<age<=max(AGES):
                    reason['stale']+=1;continue
                ages.append(age)
            if ages:
                counts['fresh_explicit_venue_context']+=1
                for limit in AGES:
                    support[str(limit)]+=int(min(ages)<=limit)
                both5+=int(len(ages)==len(VENUES))
            elif reason['invalid_or_conflicting_latest']:
                counts['invalid_or_conflicting_latest']+=1
            elif reason['stale']:
                counts['stale_explicit_venue']+=1
            else:
                counts['missing_explicit_venue']+=1
        if sum(counts.values())!=len(symbols):
            raise AssertionError('incomplete book partition')
        results.append(dict(cutoff=d.isoformat(),attested_connection=seg is not None,
            expected_symbols=len(symbols),status_counts=dict(counts),
            fresh_any_explicit_venue_by_max_age_seconds=support,
            both_explicit_venues_fresh_at_5s=both5))
    return dict(schema='bot2_book_asof_research_v1',frames=dict(census),cutoffs=results,
            independently_timed_national_bbo=0,execution_admitted=False,orders_submitted=0)


def review_rest_books(responses, symbols, opening, closing, decision):
    """Future targeted REST comparison only; no API calls.

    REST has documented explicit exchange and two distinct timestamps. One
    supplied response per frozen symbol; provider flags, nonempty top sides,
    volume scaling and timing must all be valid. Even a good venue book is
    not an independently timed per-side national BBO nor execution evidence.
    """
    if (not isinstance(symbols,(tuple,list)) or len(set(symbols))!=len(symbols)
            or not 1<=len(symbols)<=30):
        raise ValueError('invalid bounded REST book roster')
    for sym in symbols:code(sym)
    if not isinstance(responses,dict) or not set(responses)<=set(symbols):
        raise ValueError('unexpected REST response roster')
    o,c,d=map(_dt,(opening,closing,decision))
    if not o<d<c or c-o!=timedelta(minutes=390):
        raise ValueError('require a regular decision window')
    statuses=Counter();fresh_by_age={str(x):0 for x in AGES};both5=0
    venue_counts=Counter()
    for sym in symbols:
        r=responses.get(sym)
        if r is None:
            statuses['not_sampled']+=1;continue
        s,a=map(_dt,(r['requested_at'],r['received_at']))
        if not o<=s<=a<c:
            raise ValueError('invalid REST book receipt timestamps')
        if a>=d:
            statuses['not_known_asof']+=1;continue
        p=r.get('payload')
        if (not isinstance(p,dict) or type(p.get('ret_code')) is not int or p['ret_code']!=0
            or not isinstance(p.get('data'),list) or len(p['data'])!=1 or
            not isinstance(p['data'][0],dict) or p['data'][0].get('code')!=code(sym)
            or not isinstance(p['data'][0].get('books'),list) or len(p['data'][0]['books'])>10):
            statuses['unavailable_or_malformed']+=1;continue
        by=defaultdict(list)
        for b in p['data'][0]['books']:
            if not isinstance(b,dict) or b.get('exchange') not in VENUES:
                venue_counts['unknown_or_non_depth_venue']+=1;continue
            by[b['exchange']].append(b)
        ages=[];reason=Counter()
        for venue,books in by.items():
            if len(books)!=1:
                reason['invalid_or_ambiguous']+=1;continue
            b=books[0]
            t=_ms(b.get('exchange_data_time_ms'));sent=_ms(b.get('server_send_to_client_time_ms'))
            precision=b.get('order_volume_precision')
            if (t is None or sent is None or not o<=t<=sent<=a or not s<=sent
                or type(precision) is not int or not 0<=precision<=6
                or any(type(b.get(k)) is not int or b[k]<=0 for k in ('bid_flag','ask_flag'))):
                reason['invalid_or_ambiguous']+=1;continue
            sides={}
            for k in ('bid_list','ask_list'):
                rr=b.get(k)
                if not isinstance(rr,list) or not rr or not isinstance(rr[0],dict):break
                v=rr[0].get('volume')
                if type(v) is not int or not 0<v<=10**16:break
                sides[k]=[dict(price=rr[0].get('price'),volume=v/(10**precision))]
            if len(sides)!=2:
                reason['invalid_or_ambiguous']+=1;continue
            _,item=_book(dict(exchange=venue,data_time_ms=b['exchange_data_time_ms'],**sides))
            if not isinstance(item,tuple):
                reason['invalid_or_ambiguous']+=1;continue
            age=(d-t).total_seconds()
            if not 0<age<=max(AGES):
                reason['stale']+=1;continue
            ages.append(age);venue_counts['fresh_'+venue]+=1
        if ages:
            statuses['fresh_explicit_venue_context']+=1
            both5+=int(len(ages)==len(VENUES))
            for limit in AGES:fresh_by_age[str(limit)]+=int(min(ages)<=limit)
        elif reason['invalid_or_ambiguous']:statuses['invalid_or_ambiguous']+=1
        elif reason['stale']:statuses['stale']+=1
        else:statuses['missing_explicit_venue']+=1
    return dict(schema='bot2_rest_venue_book_research_v1',expected_symbols=len(symbols),cutoff=d.isoformat(),
        status_counts=dict(statuses),fresh_any_explicit_venue_by_max_age_seconds=fresh_by_age,
        both_explicit_venues_fresh_at_5s=both5,venue_counts=dict(venue_counts),
        independently_timed_national_bbo=0,execution_admitted=False,orders_submitted=0)
