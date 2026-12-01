"""Disposable-only durable heartbeat replay protection.

Requires an externally managed authenticated producer and a dedicated trusted
writer connection in any future deployment. Never authorizes trading.
"""
from intraday_authenticated_heartbeat_envelope import verify, EnvelopeBlocked

class ReplayBlocked(RuntimeError): pass

def accept_disposable(connection,payload,signature,*,secret,expected_producer,now):
    # Atomic serialization using an advisory transaction lock even when no row exists.
    # Caller must provide a disposable database connection with autocommit OFF.
    if connection.autocommit:
        raise ReplayBlocked("autocommit_not_allowed")
    if not isinstance(expected_producer,str) or not expected_producer:
        raise ReplayBlocked("invalid_producer")
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",(expected_producer,))
            cur.execute("""SELECT last_sequence FROM intraday_paper.heartbeat_replay_watermarks
                WHERE producer_id=%s FOR UPDATE""",(expected_producer,))
            found=cur.fetchone()
            last=found[0] if found else 0
            result=verify(payload,signature,secret=secret,expected_producer=expected_producer,
                          last_sequence=last,now=now)
            cur.execute("""INSERT INTO intraday_paper.heartbeat_replay_watermarks
                (producer_id,last_sequence) VALUES (%s,%s)
                ON CONFLICT (producer_id) DO UPDATE SET last_sequence=EXCLUDED.last_sequence,
                updated_at=now() WHERE intraday_paper.heartbeat_replay_watermarks.last_sequence < EXCLUDED.last_sequence
                RETURNING last_sequence""",(expected_producer,payload["sequence"]))
            written=cur.fetchone()
            if written is None or written[0]!=payload["sequence"]:
                raise ReplayBlocked("watermark_not_advanced")
        connection.commit()
        return dict(result, durable_replay_watermark_verified=True,
                    heartbeat_healthy=False,execution_enabled=False,entry_permitted=False)
    except Exception:
        connection.rollback()
        raise
