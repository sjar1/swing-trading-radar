"""Research-only 500-stock IEX snapshot latency repair candidate.

Exact existing 504-name/6-batch membership, fixed 3/2/1 waves, 26+4
priority last, no new requests, retries, or orders. Only the injected
read-only GET or explicitly constructed finite quote transport can connect.
No default invocation or change to any active collector/workflow. A faster
response does not establish fresh quote pairs or trading readiness.
"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone
import http.client
import json
import re
import ssl
from threading import Lock
from urllib.parse import urlencode
from bot2_data_confidence import timestamp
from bot2_data_cohort import positive
from bot2_ranked_data_challenger import freeze,digest

VERSION='priority_parallel_snapshot_3_2_1_v1'
BENCHMARKS=('SPY','QQQ','DIA','IWM') # existing collector ordering
WAVES=((0,1,2),(3,4),(5,))
SIZES=(100,100,100,100,74,30)
BUDGET=4.0
MAX_BYTES=2*1024*1024


def plan(snapshot,published,prior_dates):
    p=freeze(snapshot,published,prior_dates)
    names=tuple(sorted(snapshot['volumes']))
    q=tuple(p['original_cohort'])
    if len(q)!=26 or not set(q)<=set(names) or len(set(q))!=26:
        raise ValueError('exact prior-only quality cohort required')
    # Same membership/order as existing serial quote_snapshot for 504 names.
    priority=tuple(s for s in names if s in q)+BENCHMARKS
    others=tuple(s for s in names if s not in q)
    batches=tuple(others[i:i+100] for i in range(0,len(others),100))+(priority,)
    if tuple(map(len,batches))!=SIZES or len(set(s for b in batches for s in b))!=504:
        raise ValueError('exact six-batch plan required')
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],
        opening=p['opening'],closing=p['closing'],published=p['selection_published'],
        names=names,cohort=q,batches=batches,roster_digest=digest(names),
        cohort_digest=digest(q))


def _paths(p):
    return tuple('/v2/stocks/quotes/latest?'+urlencode(dict(symbols=','.join(b),feed='iex'))
                 for b in p['batches'])


class QuoteReadError(Exception):
    """Sanitized error category; never include a provider payload or credential."""
    def __init__(self,reason,code=None):
        super().__init__(reason);self.code=code


class OneShotIEX:
    """Finite, exact-scope HTTPS GET adapter for separate approval/integration.

    No environment/credential retrieval; caller must verify data-only access
    and authorize its actual use. Same fixed six URLs, no redirects, retry,
    response logging, account/order APIs, or arbitrary path acceptance.
    """
    def __init__(self,key,secret,snapshot,published,prior_dates,*,data_only_verified=False):
        if data_only_verified is not True:
            raise ValueError('data-only scope not verified')
        if not all(isinstance(v,str) and re.fullmatch(r'[!-~]{1,256}',v) for v in (key,secret)):
            raise ValueError('invalid data credential')
        self._paths=frozenset(_paths(plan(snapshot,published,prior_dates)))
        self._key=key;self._secret=secret;self._used=set();self._lock=Lock()
        self._active=0;self._blocked=False

    def read(self,path):
        with self._lock:
            if self._blocked or path not in self._paths or path in self._used or self._active>=3:
                raise QuoteReadError('not_allowed')
            self._used.add(path);self._active+=1
        conn=None
        try:
            # Finite socket timeout; cutoff enforced independently on receipt.
            # Timeout is not a claim of exact whole-request wall-clock timeout.
            conn=http.client.HTTPSConnection('data.alpaca.markets',timeout=2.0,
                                            context=ssl.create_default_context())
            conn.request('GET',path,headers={'APCA-API-KEY-ID':self._key,
                         'APCA-API-SECRET-KEY':self._secret,'Accept':'application/json'})
            response=conn.getresponse()
            if response.status!=200:raise QuoteReadError('data_http',response.status)
            raw=response.read(MAX_BYTES+1)
            if len(raw)>MAX_BYTES:raise QuoteReadError('response_too_large')
            data=json.loads(raw)
            if not isinstance(data,dict):raise QuoteReadError('invalid_response')
            return data
        except QuoteReadError:
            with self._lock:self._blocked=True
            raise
        except Exception:
            with self._lock:self._blocked=True
            raise QuoteReadError('transport_or_protocol') from None
        finally:
            with self._lock:self._active-=1
            if conn is not None:
                try:conn.close()
                except Exception:pass


def _wave(items,fn):
    with ThreadPoolExecutor(max_workers=len(items)) as pool:
        return [f.result() for f in [pool.submit(fn,i) for i in items]]


def _age(age):
    return ('future' if age<0 else 'age_le_2s' if age<=2 else
            'age_2_to_5s' if age<=5 else 'age_5_to_60s' if age<=60 else 'age_gt_60s')


def _summary(names,rows):
    c=Counter(rows[s] for s in names)
    return dict(requested=len(names),counts=dict(c),within_2s=c['age_le_2s'],
                within_5s=c['age_le_2s']+c['age_2_to_5s'],
                within_60s=c['age_le_2s']+c['age_2_to_5s']+c['age_5_to_60s'])


def capture(snapshot,published,prior_dates,*,get,clock=None,run_wave=_wave):
    """One bounded snapshot, not a live decision clock. Caller authenticates
    data/transport and prior archive. No automatic invocation or retries.

    Common cutoff = actual end of observation. A separate 4s deadline
    reports actual timeliness. Quotes that arrive past it remain descriptive
    and cannot qualify as timely. Stop launching future waves after failed
    or structurally invalid batch, deadline miss, or invalid timing; already-in-flight
    work may finish, never credit it with an invented earlier timestamp.
    Valid sparse responses remain missing, but do not prevent priority reads.
    """
    p=plan(snapshot,published,prior_dates);paths=_paths(p)
    clock=clock or (lambda:datetime.now(timezone.utc))
    start=timestamp(clock());deadline=start+timedelta(seconds=BUDGET)
    o,c=map(timestamp,(p['opening'],p['closing']))
    if not o<=start<c or not timestamp(p['published'])<=start:
        raise ValueError('regular session and published roster required')
    results={};halt=None;previous_wave_end=start;wave_clock_ok=True
    def observe(i):
        requested=timestamp(clock())
        if not start<=requested<min(c,deadline):
            return (i,dict(status='not_requested_deadline',called=False,requested_at=None,received_at=None),None)
        try:
            response=get(paths[i]);received=timestamp(clock())
            rec=dict(status='received',called=True,requested_at=requested,received_at=received)
            if not requested<=received:
                rec['status']='invalid_clock';return i,rec,None
            quotes=response.get('quotes') if isinstance(response,dict) else None
            if not isinstance(quotes,dict) or not set(quotes)<=set(p['batches'][i]):
                rec['status']='invalid_payload';return i,rec,None
            return i,rec,quotes
        except Exception as exc:
            received=timestamp(clock())
            code=getattr(exc,'code',None)
            if code is None:code=getattr(exc,'status_code',None)
            return (i,dict(status='access_or_throttle_stop' if code in (401,403,429) else 'request_error',
                           called=True,requested_at=requested,received_at=received),None)
    for wave in WAVES:
        if halt is not None:break
        returned=run_wave(wave,observe)
        if not isinstance(returned,(tuple,list)) or sorted(q[0] for q in returned)!=list(wave):
            raise ValueError('wave receipt membership')
        for i,r,q in returned:results[i]=(r,q)
        # A backward jump between sequential waves cannot become fresh.
        called=[r for _,r,_ in returned if r['called']]
        if any(r['requested_at']<previous_wave_end or r['received_at']<r['requested_at'] for r in called):
            wave_clock_ok=False;halt='invalid_wave_clock'
        elif any(r['status']!='received' for _,r,_ in returned):
            halt='failed_or_unrequested_wave'
        elif any(r['received_at']>=min(c,deadline) for _,r,_ in returned):
            halt='deadline_elapsed'
        if called:previous_wave_end=max(r['received_at'] for r in called)
    completed=timestamp(clock())
    statuses={};stamps={};batches=[];calls=0;timely_names=0;timely_batches=0
    chronology=wave_clock_ok and start<=completed and completed<=c
    for i,b in enumerate(p['batches']):
        r,q=results.get(i,(dict(status='not_requested_halted',called=False,
                                 requested_at=None,received_at=None),None))
        req,rec=r['requested_at'],r['received_at'];calls+=int(r['called'])
        good_clock=not r['called'] or start<=req<=rec<=completed
        chronology=chronology and good_clock
        valid_receipt=r['status']=='received' and good_clock
        timely=valid_receipt and rec<min(c,deadline)
        timely_batches+=int(timely)
        # This is returned symbol keys before deadline, NOT fresh quote counts.
        timely_names+=len(q) if timely else 0
        for s in b:
            if not r['called']:state='not_requested'
            elif not valid_receipt:state='request_error'
            elif s not in q:state='missing'
            else:
                row=q[s]
                try:
                    event=timestamp(row['t'])
                    if not all(positive(row[k]) for k in ('bp','ap','bs','as')) or not row['bp']<row['ap']:
                        raise ValueError('bad quote')
                    state=_age((rec-event).total_seconds())
                    if state.startswith('age_'):stamps[s]=event
                except (KeyError,TypeError,ValueError,OverflowError):
                    state='invalid'
            statuses[s]=state
        batches.append(dict(batch=i,requested=len(b),status=r['status'],called=r['called'],
            requested_at=req.isoformat() if req else None,received_at=rec.isoformat() if rec else None,
            returned_symbols=len(q) if valid_receipt else 0,received_before_deadline=timely,
            duration_seconds=(rec-req).total_seconds() if req and rec else None))
    common=dict(statuses)
    if chronology:
        for s,t in stamps.items():common[s]=_age((completed-t).total_seconds())
    groups={'universe':p['names'],'quality_cohort':p['cohort'],'benchmarks':BENCHMARKS}
    own={k:_summary(names,statuses) for k,names in groups.items()}
    shared={k:_summary(names,common) for k,names in groups.items()} if chronology else None
    if shared and any(shared[k][n]>own[k][n] for k in groups for n in ('within_2s','within_5s','within_60s')):
        raise AssertionError('unexpected freshness gain')
    if len(statuses)!=504 or not 0<=calls<=6:raise AssertionError('population or request bound')
    all_batches=chronology and completed<min(c,deadline) and halt is None and calls==6 and timely_batches==6
    full=all_batches and timely_names==504
    return dict(version=VERSION,session=p['session'],snapshot_id=p['snapshot_id'],
        status='complete_transport_snapshot' if full else 'partial_or_late_snapshot',stop=halt,
        batch_policy=VERSION,priority_requested=30,started=start.isoformat(),
        completed=completed.isoformat(),deadline=deadline.isoformat(),
        elapsed_seconds=(completed-start).total_seconds(),batch_plan=list(SIZES),
        batch_receipts=batches,attempted_requests=calls,request_cap=6,retries=0,
        supplied_symbol_keys_before_deadline=timely_names,timely_batches=timely_batches,
        all_received_before_deadline=bool(all_batches),all_symbol_keys_received_before_deadline=bool(full),
        deadline_freshness=shared if all_batches else None,
        missing_or_late_symbol_keys=504-timely_names,own_receipt=own,
        common_cutoff=dict(status='ok' if chronology else 'unavailable',through=completed.isoformat(),groups=shared),
        common_fresh_5s_shortfall_to_376=None if shared is None else max(0,376-shared['universe']['within_5s']),
        own_fresh_5s_shortfall_to_376=max(0,376-own['universe']['within_5s']),
        required_other_peers=375,raw_values_retained=False,execution_admitted=False,
        actual_direction_pairs_verified=False,orders_submitted=0)
