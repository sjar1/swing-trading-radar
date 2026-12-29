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
