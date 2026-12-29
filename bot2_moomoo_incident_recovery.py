"""Offline recovery planning for the Dec29 Moomoo stream incident.

No network, credentials, orders or changes to the immutable pilot.
"""
from math import ceil

def incident(receipt, *, byte_limit=32*1024**2, frame_limit=100000):
    s=receipt['stream']
    n=s['frames_received']; b=s['observed_wire_bytes']
    before=receipt['subscription_before']; after=receipt['subscription_after']
    return dict(byte_cap_crossed=b>byte_limit, frame_cap_crossed=n>frame_limit,
                quota_delta=after['used']-before['used'],
                cleanup_ack=s['cleanup_ack'], connection_closed=s['connection_closed'],
                release_verified=receipt['quota_release_verified'],
                retry_allowed=False, admitted_for_execution=False)

def capacity(bytes_seen, frames_seen, seconds_seen, *, seconds_target=360, margin=2):
    if any(type(x) is not int or x<=0 for x in (bytes_seen,frames_seen,seconds_seen,seconds_target,margin)):
        raise ValueError('positive integer inputs required')
    return dict(projected_wire_bytes=ceil(bytes_seen*seconds_target*margin/seconds_seen),
                projected_frames=ceil(frames_seen*seconds_target*margin/seconds_seen),
                retained_raw_frames=0, projection_only=True)

def cleanup_gate(before, after, *, own_session_ack, connection_closed):
    # A socket close alone is not proof of provider-side release.
    valid=lambda x: isinstance(x,dict) and x.get('status')=='verified' and all(type(x.get(k)) is int for k in ('total','used','remaining')) and x['total']==300 and 0<=x['used']<=300 and x['remaining']==300-x['used']
    restored=valid(before) and valid(after) and before==after
    return dict(quota_restored=restored, cleanup_confirmed=bool(restored and own_session_ack is True and connection_closed is True),
                retry_allowed=False, admitted_for_execution=False)


def incident_window(receipt):
    """Bound incident duration using *finish* inclusive of cleanup, not a cut time."""
    from bot2_data_confidence import timestamp
    s=receipt['stream']
    t=timestamp(s['observation_start']); e=timestamp(s['observation_end'])
    finish=timestamp(receipt['finished_at'])
    if not t<e or finish<t:raise ValueError('invalid observed report chronology')
    from math import ceil
    upper=ceil(min(e,finish).__sub__(t).total_seconds())
    return dict(max_observed_seconds=upper,exact_stop_time_known=False,
                max_reached_complete_minute_boundaries=upper//60,
                actual_completed_windows_verified=0,
                projected_six_minute_twofold_lower_bound=capacity(
                    s['observed_wire_bytes'],s['frames_received'],max(1,upper)),
                projection_is_lower_bound_not_capacity_guarantee=True)


def cleanup_ack_review(frames, *, request_id='bot2-remove-own-session',
                       max_frames=50_000, max_bytes=256*1024**2):
    """Offline parser; never send anything or retain frame content.

    Caller supplies only replies observed after sending one documented
    remove_session on the SAME authenticated connection. No new session,
    no global unsubscribe. Separate finite frame/byte/time budgets in runner.
    """
    if request_id!='bot2-remove-own-session' or type(max_frames) is not int or not 0<max_frames<=50_000 or type(max_bytes) is not int or not 0<max_bytes<=256*1024**2:
        raise ValueError('invalid cleanup budget')
    from bot2_moomoo_bounded_review import MESSAGE_LIMIT, PUSH_TYPES
    n=b=0;status='no_matching_ack'
    for f,size in frames:
        if type(size) is not int or not 0<size<=MESSAGE_LIMIT:
            status='invalid_message_size';break
        n+=1;b+=size
        if n>max_frames or b>max_bytes:
            status='cleanup_budget_exceeded';break
        if not isinstance(f,dict):
            status='invalid_response';break
        if 'ret_code' in f:
            if type(f['ret_code']) is not int or f['ret_code']!=0:
                status='business_error';break
            d=f.get('data')
            if isinstance(d,dict) and d.get('id')==request_id:
                if type(d.get('code')) is int and d['code']==0 and f.get('skipped',[])==[]:
                    status='own_session_ack'
                else:status='invalid_matching_ack'
                break
            # A success for another explicitly identified request cannot
            # confirm teardown. Continue bounded draining.
            if isinstance(d,dict) and isinstance(d.get('id'),str):continue
            status='unrecognized_response';break
        elif f.get('type') not in PUSH_TYPES:
            status='unrecognized_response';break
    return dict(status=status,own_session_ack=status=='own_session_ack',
                frames=n,wire_bytes=b,retry_allowed=False)


def delayed_quota_review(before, reads, *, own_session_ack, connection_closed):
    """Review at most three *already authorized* account quota observations.

    Account totals are shared/deduplicated; equal totals cannot prove ownership
    or session teardown. No polling/network, no retry permission.
    """
    from bot2_data_confidence import timestamp
    if not isinstance(reads,(tuple,list)) or len(reads)>3:
        raise ValueError('at most three previously authorized observations')
    result=[];prev=None
    for item in reads:
        at=timestamp(item['received_at'])
        if prev is not None and at<=prev:raise ValueError('non-independent receipt times')
        prev=at
        g=cleanup_gate(before,item['quota'],own_session_ack=own_session_ack,connection_closed=connection_closed)
        result.append(dict(received_at=at.isoformat(),quota_restored=g['quota_restored'],
                           cleanup_confirmed=g['cleanup_confirmed']))
    last=result[-1] if result else {}
    return dict(receipts=result,latest_quota_restored=last.get('quota_restored',False),
                latest_cleanup_confirmed=last.get('cleanup_confirmed',False),
                account_quota_not_session_identity=True,retry_allowed=False,admitted_for_execution=False)
