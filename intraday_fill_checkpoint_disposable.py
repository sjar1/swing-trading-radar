"""Atomic disposable checkpoint and fill ingestion; never broker execution."""
import hashlib
import json
from intraday_atomic_fill_ingestion import ingest
from intraday_alpaca_fill_parser import normalize_fills

def _batch_digest(normalized):
    # Canonical order-independent content fingerprint, including price and timestamp.
    # Digest is scoped to account and sequence by receipt's composite primary key.
    records=[{"account_id":r["account_id"],"fill_id":r["fill_id"],
              "order_id":r["order_id"],"symbol":r["symbol"],"side":r["side"],
              "quantity":str(r["quantity"].normalize()),
              "price":str(r["price"].normalize()),
              "filled_at":r["filled_at"].isoformat()} for r in normalized]
    records.sort(key=lambda r:r["fill_id"])
    return hashlib.sha256(json.dumps(records,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()

def ingest_checkpoint(conn,account_id,activities,sequence,fail_at=None):
    if not isinstance(sequence,int) or isinstance(sequence,bool) or sequence<1:
        raise ValueError("invalid_checkpoint_sequence")
    if not activities:
        raise ValueError("empty_checkpoint_batch")
    # Parse before opening the transaction. Duplicate IDs and malformed fills fail closed.
    normalized=normalize_fills(activities,account_id)
    digest=_batch_digest(normalized)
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
            cur.execute("""SELECT batch_digest FROM intraday_paper.fill_checkpoint_receipts_disposable
                           WHERE account_id=%s AND sequence=%s FOR UPDATE""",(account_id,sequence))
            receipt=cur.fetchone()
            if previous is not None and sequence==previous[0]:
                if receipt is None or receipt[0]!=digest:
                    raise ValueError("checkpoint_replay_digest_mismatch")
            elif receipt is not None:
                raise ValueError("checkpoint_receipt_conflict")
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
                cur.execute("""INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable
                               (account_id,sequence,batch_digest) VALUES (%s,%s,%s)""",
                            (account_id,sequence,digest))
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
