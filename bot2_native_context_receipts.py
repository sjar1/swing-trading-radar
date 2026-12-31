"""Offline request/receipt adapter for the native-context challenger.

This constructs a bounded proposal only. No HTTP, credentials or workflow.
Alpaca historical bars have no per-row publication/revision timestamp here:
request start is a conservative lower bound on an observed revision, response
receipt is the actual availability clock. This does not prove bar finality.
"""
from datetime import timedelta
from bot2_crossfeed_asof import _dt, M
from bot2_ranked_data_challenger import freeze
from bot2_dia_quote_clock import plan
from bot2_native_context_rolling50 import SOURCE
from bot2_moomoo_readonly import BENCHMARKS

ENDPOINT='/v2/stocks/bars'
VERSION='native_context_receipts_v1'
MAX_BATCH=168


def proposal(snapshot,published,prior,decision):
    p=freeze(snapshot,published,prior)
    d=_dt(decision)
    if d not in plan(snapshot)[0]:raise ValueError('foreign decision')
    names=tuple(p['ranked'])+BENCHMARKS
    batches=[]
    for i in range(0,504,MAX_BATCH):
        batch=names[i:i+MAX_BATCH]
        batches.append(dict(endpoint=ENDPOINT,params=dict(symbols=','.join(batch),
            timeframe='5Min',feed='iex',adjustment='raw',start=(d-25*M).isoformat(),
            end=(d-5*M-timedelta(seconds=1)).isoformat(),limit=10000),names=batch))
    return dict(version=VERSION,snapshot_id=p['snapshot_id'],decision=d.isoformat(),
                earliest_request=(d-5*M).isoformat(),batches=batches,
                max_requests=3,max_rows=2016,retries=0,network_calls=0,
                execution_admitted=False)


def normalize(snapshot,published,prior,decision,batch_id,receipt):
    """Normalize one exact requested batch. Caller must authenticate its
    transport and record actual UTC request/receipt times, not reconstruct them.
    Missing names/labels remain missing. Reject partial pagination and foreign
    labels/symbols. No network, no retained raw records.
    """
    p=proposal(snapshot,published,prior,decision)
    if type(batch_id) is not int or not 0<=batch_id<len(p['batches']):
        raise ValueError('unplanned batch')
    b=p['batches'][batch_id]
    if receipt.get('endpoint')!=b['endpoint'] or receipt.get('params')!=b['params']:
        raise ValueError('request mismatch')
    start,end=map(_dt,(receipt['requested_at'],receipt['received_at']))
    d=_dt(decision)
    if not d-5*M<=start<=end<d:
        raise ValueError('request before completion or late')
    payload=receipt['payload']
    if not isinstance(payload,dict) or 'next_page_token' not in payload or payload.get('next_page_token') or not isinstance(payload.get('bars'),dict):
        raise ValueError('incomplete or paginated batch')
    bars=payload['bars']
    if not set(bars)<=set(b['names']):
        raise ValueError('foreign symbol')
    labels={d-i*M for i in (25,20,15,10)}
    result=[]
    for sym,rows in bars.items():
        if not isinstance(rows,list) or len(rows)>4:
            raise ValueError('unbounded or invalid bar list')
        seen=set()
        for row in rows:
            t=_dt(row['t'])
            if t not in labels or t in seen:
                raise ValueError('foreign or duplicate bar label')
            seen.add(t)
            result.append(dict(source=SOURCE,symbol=sym,label=t,revision_at=start,received_at=end,
                               **{k:row.get(k) for k in ('o','h','l','c','v')}))
    return result
