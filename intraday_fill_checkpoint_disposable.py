"""Atomic disposable checkpoint and fill ingestion; never broker execution."""
from intraday_atomic_fill_ingestion import ingest
from intraday_alpaca_fill_parser import normalize_fills

def ingest_checkpoint(conn,account_id,activities,sequence,fail_at=None):
    if not isinstance(sequence,int) or isinstance(sequence,bool) or sequence<1:
        raise ValueError("invalid_checkpoint_sequence")
    if not activities:
        raise ValueError("empty_checkpoint_batch")
    # Parse before opening the transaction. Duplicate IDs and malformed fills fail closed.
    normalized=normalize_fills(activities,account_id)
    with conn.transaction():
        with conn.cursor() as cur:
            # Account-scoped advisory transaction lock serializes checkpoint updates,
            # including the first checkpoint row before it exists.
            cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))",
                        ("intraday_paper_checkpoint:"+account_id,))
            cur.execute("""SELECT sequence,fill_count FROM intraday_paper.fill_checkpoint_disposable
                           WHERE account_id=%s FOR UPDATE""",(account_id,))
            previous=cur.fetchone()
            if previous is not None and sequence<previous[0]:
                raise ValueError("checkpoint_regression")
            if previous is not None and sequence>previous[0]+1:
                raise ValueError("checkpoint_gap")
            if previous is None and sequence!=1:
                raise ValueError("checkpoint_initial_gap")
            result=ingest(conn,account_id,activities)
            if fail_at=="before_checkpoint":
                raise RuntimeError("simulated_crash_before_checkpoint")
            cur.execute("""SELECT count(*) FROM intraday_paper.broker_fills_disposable
                           WHERE account_id=%s""",(account_id,))
            count=cur.fetchone()[0]
            if previous is not None and sequence==previous[0]:
                if count!=previous[1] or result["inserted"]!=0:
                    raise ValueError("checkpoint_replay_mismatch")
            else:
                cur.execute("""INSERT INTO intraday_paper.fill_checkpoint_disposable
                              (account_id,sequence,fill_count) VALUES (%s,%s,%s)
                              ON CONFLICT(account_id) DO UPDATE
                              SET sequence=EXCLUDED.sequence,fill_count=EXCLUDED.fill_count,
                                  updated_at=now()""",(account_id,sequence,count))
            if fail_at=="before_commit":
                raise RuntimeError("simulated_crash_before_commit")
    if fail_at=="after_commit":
        raise RuntimeError("simulated_crash_after_commit")
    return {**result,"sequence":sequence,"fill_count":count,"certified":False,
            "entry_permitted":False,"execution_enabled":False}
