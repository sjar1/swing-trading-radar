"""Offline authenticated heartbeat envelope verifier.

HMAC proves possession of a shared secret, not independent reconciliation.
Never enables trading or writes to broker/database.
"""
import hashlib
import hmac
import json
from datetime import datetime, timezone

class EnvelopeBlocked(ValueError): pass
FIELDS=("version","producer_id","sequence","observed_at","evidence")

def canonical(payload):
    if not isinstance(payload,dict) or set(payload)!=set(FIELDS):
        raise EnvelopeBlocked("invalid_envelope_fields")
    return json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("utf-8")

def verify(payload, signature, *, secret, expected_producer, last_sequence, now, max_age_seconds=90):
    if not isinstance(secret,bytes) or len(secret)<32 or not isinstance(signature,str) or len(signature)!=64:
        raise EnvelopeBlocked("invalid_authentication_inputs")
    if not isinstance(expected_producer,str) or not expected_producer or type(last_sequence) is not int or last_sequence<0:
        raise EnvelopeBlocked("invalid_identity_or_sequence")
    if not isinstance(now,datetime) or now.tzinfo is None or type(max_age_seconds) is not int or not 1<=max_age_seconds<=300:
        raise EnvelopeBlocked("invalid_clock")
    raw=canonical(payload)
    expected=hmac.new(secret,raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature,expected):
        raise EnvelopeBlocked("signature_mismatch")
    if payload["version"]!=1 or payload["producer_id"]!=expected_producer:
        raise EnvelopeBlocked("unrecognized_producer")
    sequence=payload["sequence"]
    if type(sequence) is not int or sequence<=last_sequence:
        raise EnvelopeBlocked("replayed_sequence")
    timestamp=payload["observed_at"]
    if not isinstance(timestamp,str): raise EnvelopeBlocked("invalid_timestamp")
    try: observed=datetime.fromisoformat(timestamp.replace("Z","+00:00"))
    except ValueError as exc: raise EnvelopeBlocked("invalid_timestamp") from exc
    if observed.tzinfo is None: raise EnvelopeBlocked("naive_timestamp")
    age=(now.astimezone(timezone.utc)-observed.astimezone(timezone.utc)).total_seconds()
    if age<0 or age>max_age_seconds: raise EnvelopeBlocked("stale_or_future")
    if not isinstance(payload["evidence"],dict): raise EnvelopeBlocked("invalid_evidence")
    # Authentication alone does not establish independent evidence or safe trading.
    return {"status":"AUTHENTICATED_ENVELOPE_ONLY","signature_verified":True,
        "sequence_verified_against_supplied_watermark":True,
        "producer_identity_independently_verified":False,
        "durable_replay_watermark_verified":False,
        "independent_reconciliation_verified":False,"heartbeat_healthy":False,
        "entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"database_writes":0}
