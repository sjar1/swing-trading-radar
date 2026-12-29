"""Offline proposal for exact-list teardown after the Dec29 34-unit pilot.

Source: https://open.moomoo.com/api/quote/push/subscribe
https://open.moomoo.com/api/overview/api-authority
No socket, auth, HTTP, orders, provider mutation, or live authorization.
Must not be used to re-open or manipulate the previous connection.
"""
from collections import Counter
from bot2_moomoo_stream_review import _rosters
from bot2_moomoo_readonly import BENCHMARKS,code
from bot2_moomoo_bounded_review import PUSH_TYPES,MESSAGE_LIMIT
from bot2_data_confidence import timestamp
from bot2_moomoo_incident_recovery import cleanup_gate

UNSUB='bot2-unsubscribe-exact-own-roster'
REMOVE='bot2-remove-own-session'
MAX_FRAMES=50_000
MAX_BYTES=256*1024**2
ZERO=dict(status='verified',total=300,used=0,remaining=300)


def proposal(subscribed):
    """Only exact validated 34-unit dimensions; no provider session ID."""
    bars,books=_rosters(subscribed)
    if len(bars)!=30 or books!=BENCHMARKS or subscribed['allocated']!=34:
        raise ValueError('require exact 34-unit design')
    return dict(unsubscribe=dict(id=UNSUB,action='unsubscribe',
                kline=[dict(symbol=code(s),period='1m',adjust='none') for s in bars],
                order_book=[code(s) for s in books]),
                remove=dict(id=REMOVE,action='remove_session'),allocated=34,
                requires_independent_authorization=True,network_calls=0)


def ack_census(frames,request_id,*,max_frames=MAX_FRAMES,max_bytes=MAX_BYTES):
    """Bounded offline parser. Unknown shapes are never a success.

    Only counts of fixed permissible field shapes are retained. Unrelated
    successful responses/pushes and unknown non-error control shapes may
    precede a matching ACK; don't stop solely because a shape is unknown.
    Business errors, invalid matching responses, oversize/corruption stop.
    Caller must separately enforce monotonic deadline, same own session.
    """
    if request_id not in (UNSUB,REMOVE) or type(max_frames) is not int or not 0<max_frames<=MAX_FRAMES or type(max_bytes) is not int or not 0<max_bytes<=MAX_BYTES:
        raise ValueError('invalid cleanup bound')
    n=b=0;shape=Counter();status='no_matching_ack'
    for f,size in frames:
        if type(size) is not int or not 0<size<=MESSAGE_LIMIT:
            status='invalid_message_size';break
        n+=1;b+=size
        if n>max_frames or b>max_bytes:
            status='cleanup_budget_exceeded';break
        if not isinstance(f,dict):
            status='invalid_response';break
        if 'ret_code' in f and (type(f['ret_code']) is not int or f['ret_code']!=0):
            shape['business_or_invalid_status']+=1;status='business_or_invalid_status';break
        d=f.get('data')
        match=isinstance(d,dict) and d.get('id')==request_id
        if match:
            shape['matching_nested_id']+=1
            # Top-level ID if present cannot conflict with the requested ID.
            if (type(f.get('ret_code')) is int and f['ret_code']==0
                and type(d.get('code')) is int and d['code']==0
                and f.get('skipped',[])==[] and f.get('id',request_id)==request_id):
                status='matching_ack';break
            status='invalid_matching_ack';break
        if f.get('id')==request_id:
            shape['matching_top_id_without_nested_ack']+=1
            # Not the documented success shape, no confirmation.
            continue
        if f.get('type') in PUSH_TYPES:
            shape['known_push']+=1
        elif isinstance(d,dict) and isinstance(d.get('id'),str):
            shape['other_nested_id']+=1
        else:
            shape['unrecognized_control_shape']+=1
            if 'ret_code' in f:shape['unknown_has_ret_code']+=1
            if 'data' in f:shape['unknown_has_data']+=1
            if 'id' in f:shape['unknown_has_top_id']+=1
            if 'type' in f:shape['unknown_has_type']+=1
    return dict(status=status,request_id=request_id,matching_ack=status=='matching_ack',frames=n,wire_bytes=b,
                shape_counts=dict(shape),raw_frames_retained=0,retry_allowed=False)


def reconcile(before,unsub_ack,while_open,remove_ack,after_close,*,closed,same_session_attested):
    """Two actual independently timed quota observations, no polling here.

    Receipts are ordered by observed_at, not a simulated clock. A zero quota
    can be shared/deduplicated, so require BOTH ACKs, same-session attestation,
    open-connection and post-close zeros, and no outstanding personal usage.
    """
    keys=('observed_at','quota')
    for item in (before,while_open,after_close):
        if not isinstance(item,dict) or not all(k in item for k in keys):raise ValueError('missing receipt')
    times=[timestamp(r['observed_at']) for r in (before,while_open,after_close)]
    if not times[0]<times[1]<times[2]:raise ValueError('nonindependent quota times')
    q=[r['quota'] for r in (before,while_open,after_close)]
    ack=lambda x,key:isinstance(x,dict) and x.get('request_id')==key and x.get('status')=='matching_ack' and x.get('matching_ack') is True
    a=ack(unsub_ack,UNSUB);b=ack(remove_ack,REMOVE)
    cleared=all(v==ZERO for v in q)
    gate=cleanup_gate(q[0],q[2],own_session_ack=a and b,connection_closed=closed)
    return dict(before_zero=q[0]==ZERO,while_open_zero=q[1]==ZERO,after_close_zero=q[2]==ZERO,
        exact_unsubscribe_ack=a,remove_ack=b,connection_closed=closed is True,
        same_session_attested=same_session_attested is True,
        cleanup_confirmed=bool(cleared and gate['cleanup_confirmed'] and same_session_attested is True),
        retry_allowed=False,admitted_for_execution=False,network_calls=0)
