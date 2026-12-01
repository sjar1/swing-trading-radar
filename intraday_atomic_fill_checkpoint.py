"""Disposable-only atomic fill and checkpoint unit of work.

The outer transaction encloses fill ingestion and checkpoint receipt advancement.
No broker transport or production connection is configured by this module.
"""
import json
from intraday_atomic_fill_ingestion import ingest
from intraday_checkpoint_advancement import advance, CheckpointBlocked


def ingest_checkpointed(conn, account_id, sequence, activities, fail_after_fills=False):
    # Canonical payload digest prevents an identical sequence with changed activities
    # from being accepted. Never use a cursor timestamp alone as the receipt.
    if not isinstance(account_id, str) or not account_id.strip():
        raise CheckpointBlocked("invalid_account")
    if type(sequence) is not int or sequence < 1:
        raise CheckpointBlocked("invalid_sequence")
    if not isinstance(activities, list):
        raise CheckpointBlocked("invalid_activities")
    try:
        payload = json.dumps(activities, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    except (TypeError, ValueError, UnicodeError) as exc:
        raise CheckpointBlocked("invalid_activities") from exc
    with conn.transaction():
        with conn.cursor() as cur:
            # Per-account advisory transaction lock serializes the complete fill and
            # checkpoint unit of work, including concurrent calls from different workers.
            cur.execute(
                "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                (account_id,),
            )
        # Replay check must happen BEFORE fill writes; if the checkpoint is already
        # committed, validate the exact receipt and return without new ingestion.
        with conn.cursor() as cur:
            cur.execute(
                """SELECT sequence FROM intraday_paper.fill_checkpoint_disposable
                   WHERE account_id=%s FOR UPDATE""", (account_id,),
            )
            current = cur.fetchone()
            if current is not None and sequence <= current[0]:
                result = advance(conn, account_id, sequence, payload)
                if result == "already_applied":
                    return {"status": result, "inserted": 0, "execution_enabled": False}
                raise CheckpointBlocked("replay_rejected")
        fill_result = ingest(conn, account_id, activities)
        if fail_after_fills:
            raise RuntimeError("simulated_crash_after_fills")
        result = advance(conn, account_id, sequence, payload)
    return {"status": result, "inserted": fill_result["inserted"], "execution_enabled": False}
