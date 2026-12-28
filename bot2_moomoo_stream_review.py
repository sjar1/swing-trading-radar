"""Offline Moomoo quote-push receipt diagnostics, no connection or credentials.

Current KLINE updates have no documented final flag. Test both timestamp
hypotheses and require a received post-hypothetical-close update before counting
even candidate complete-minute support. Never admit for execution. ORDER_BOOK
push data_time_ms is a book timestamp, not independently timed national BBO.
"""
from collections import Counter,defaultdict
from datetime import timedelta
from bot2_data_confidence import timestamp
from bot2_moomoo_readonly import _ms,_positive,code,BENCHMARKS
from bot2_ranked_data_challenger import digest,HEADROOM,PROVIDER_LIMIT

M=timedelta(minutes=1)
MAX_FRAMES=100000
VENUES=('NASDAQ','ARCA')


def _rosters(proposal):
    if (proposal.get('status')!='proposal_only' or proposal.get('network_calls')!=0 or
            proposal.get('admitted_for_execution') is not False):
        raise ValueError('Require offline subscription proposal')
    bars=tuple(x['symbol'][3:] for x in proposal['kline'])
    books=tuple(x[3:] for x in proposal['order_book'])
    if (not set(BENCHMARKS)<=set(books)<=set(bars) or len(bars)!=len(set(bars)) or
        len(books)!=len(set(books)) or len(bars)>254 or len(books)>30 or
        len(bars)+len(books)!=proposal.get('allocated') or
        len(bars)+len(books)>PROVIDER_LIMIT-HEADROOM or
        type(proposal.get('remaining')) is not int or proposal['remaining']<HEADROOM or
        proposal['remaining']+len(bars)+len(books)>PROVIDER_LIMIT or
        digest(bars)!=proposal.get('bar_roster_sha256') or digest(books)!=proposal.get('book_roster_sha256') or
        [dict(symbol=code(s),period='1m',adjust='none') for s in bars]!=proposal['kline'] or
        [code(s) for s in books]!=proposal['order_book']):
        raise ValueError('Invalid proposal rosters')
    return bars,books


def _bar(row):
    if not isinstance(row,dict):return None
    t=_ms(row.get('time_ms'));v=tuple(row.get(k) for k in ('open_price','high_price','low_price','close_price','volume'))
    if t is None or t.second or t.microsecond or not all(_positive(x) for x in v):return None
    op,h,l,c,_=v
    return (t,v) if l<=min(op,c)<=max(op,c)<=h else None


def _book(data):
    # Require explicit known venue tag; the push schema does not establish
    # national BBO or guaranteed venue tag. Missing/unrecognized stays unknown.
    venue=data.get('exchange')
    if venue not in VENUES:return None,'unknown_venue'
    t=_ms(data.get('data_time_ms'))
    sides=[data.get(k) for k in ('bid_list','ask_list')]
    if t is None or any(not isinstance(x,list) or not x or not isinstance(x[0],dict) for x in sides):
        return venue,'missing_book_time_or_side'
    p=[s[0].get('price') for s in sides];q=[s[0].get('volume') for s in sides]
    if not all(_positive(x) for x in p+q) or p[0]>=p[1]:
        return venue,'invalid_or_crossed_book'
    return venue,(t,tuple(p+q))


def review_stream(proposal, frames, opening, closing, start, cutoff):
    bars,books=_rosters(proposal)
    o,c,s,t=map(timestamp,(opening,closing,start,cutoff))
    if (not o<=s<t<=c or c-o!=390*M or s.second or s.microsecond or t.second or t.microsecond or
        not isinstance(frames,(list,tuple)) or len(frames)>MAX_FRAMES):
        raise ValueError('Invalid bounded regular-session observation window')
    n=int((t-s)//M)
    counts=Counter();updates=defaultdict(dict);book_updates={};prev=None
    allowed_bars={code(x) for x in bars};allowed_books={code(x) for x in books}
    for record in frames:
        a=timestamp(record['received_at'])
        if prev is not None and a<prev:raise ValueError('Receive times must be chronological')
        prev=a
        if not s<=a<t:
            counts['outside_observation_window']+=1;continue
        f=record.get('frame')
        if not isinstance(f,dict):counts['malformed_frame']+=1;continue
        sent=_ms(f.get('timestamp'))
        if sent is None or not o<=sent<=a:counts['invalid_send_time']+=1;continue
        kind=f.get('type');sym=f.get('symbol');data=f.get('data')
        if kind not in ('KLINE','ORDER_BOOK'):
            counts['other_frame']+=1;continue
        roster=allowed_bars if kind=='KLINE' else allowed_books
        if not isinstance(sym,str) or sym not in roster or not isinstance(data,dict):
            counts['unrequested_or_malformed']+=1;continue
        sym=sym[3:]
        if kind=='KLINE':
            if data.get('period')!='1m' or data.get('adjust')!='none' or not isinstance(data.get('kl_list'),list) or len(data['kl_list'])>390:
                counts['wrong_dimension']+=1;continue
            for row in data['kl_list']:
                b=_bar(row)
                if b is None:
                    counts['invalid_bar']+=1
                    label=_ms(row.get('time_ms')) if isinstance(row,dict) else None
                    if label is None or label.second or label.microsecond:continue
                    values=None
                else:label,values=b
                if not s<=label<=t:
                    counts['bar_outside_labels']+=1;continue
                # A close-label point can be labeled in the future during its
                # formation; it cannot count as completed until the send time
                # crosses that label. Open-label waits a further minute.
                by_time=updates[sym,label]
                if sent in by_time:
                    if by_time[sent]!=values:
                        by_time[sent]=None;counts['conflicting_same_send']+=1
                    else:counts['identical_repeat']+=1
                else:
                    if by_time:counts['additional_bar_update']+=1
                    by_time[sent]=values
        else:
            venue,item=_book(data)
            if venue is None:
                counts['unknown_venue_book']+=1;continue
            # Latest server-send per explicit venue wins, including invalid
            # books. Equal-send conflicting payloads become unknown.
            key=sym,venue
            old=book_updates.get(key)
            if not isinstance(item,tuple) or not o<=item[0]<=sent:
                item='unusable_book'
            if old and sent==old[0] and item!=old[1]:
                item='conflicting_book'
            if old is None or sent>=old[0]:book_updates[key]=(sent,item)
    labels={}
    for name,offset in [('open_label',0),('close_label',1)]:
        candidate=seen=ambiguous=0;per_symbol=Counter()
        for sym in bars:
            for j in range(n):
                label=s+(j+offset)*M;end=s+(j+1)*M
                ds=updates.get((sym,label),{})
                if not ds:continue
                seen+=1
                newest=max(ds)
                if ds[newest] is None:
                    ambiguous+=1;continue
                if newest>=end:
                    candidate+=1;per_symbol[sym]+=1
        labels[name]=dict(expected=len(bars)*n,observed_labels=seen,
                          post_hypothetical_close_updates=candidate,
                          missing_or_unfinalized=len(bars)*n-candidate,
                          invalid_or_conflicting_latest=ambiguous,fully_supported_symbols=sum(x==n for x in per_symbol.values()),
                          benchmarks={sym:per_symbol[sym] for sym in BENCHMARKS})
    fresh=set();valid_venue_books=0
    for (sym,venue),(_,item) in book_updates.items():
        if isinstance(item,tuple) and 0<(t-item[0]).total_seconds()<=5:
            fresh.add(sym);valid_venue_books+=1
    return dict(status='diagnostic_only',expected_symbols=len(bars),expected_book_symbols=len(books),
                start=s.isoformat(),cutoff=t.isoformat(),labels=labels,frame_counts=dict(counts),
                fresh_explicit_venue_book_symbols=len(fresh),fresh_explicit_venue_books=valid_venue_books,
                book_symbols_without_fresh_explicit_venue=len(books)-len(fresh),
                final_bar_semantics_verified=False,independently_timed_national_bbo=0,
                admitted_for_execution=False)
