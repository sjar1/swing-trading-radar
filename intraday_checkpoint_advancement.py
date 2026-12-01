"""Disposable-only, transactional checkpoint receipt advancement.

Never use against production. All database operations are caller-supplied,
and the only CI caller is guarded to localhost PostgreSQL.
"""
import hashlib


class CheckpointBlocked(ValueError):
    pass


def advance(conn, account_id, sequence, batch_payload):
    if not isinstance(account_id, str) or not account_id.strip():
        raise CheckpointBlocked("invalid_account")
    if type(sequence) is not int or sequence < 1:
        raise CheckpointBlocked("invalid_sequence")
    if not isinstance(batch_payload, bytes):
        raise CheckpointBlocked("invalid_payload")
    digest = hashlib.sha256(batch_payload).hexdigest()
    with conn.transaction():
        with conn.cursor() as cur:
            # Serialize updates per account; a row lock protects against concurrent
            # duplicate sequence processing and out-of-order commits.
            cur.execute(
                """INSERT INTO intraday_paper.fill_checkpoint_disposable
                   (account_id,sequence,fill_count) VALUES (%s,0,0)
                   ON CONFLICT (account_id) DO NOTHING""",
                (account_id,),
            )
            cur.execute(
                """SELECT sequence FROM intraday_paper.fill_checkpoint_disposable
                   WHERE account_id=%s FOR UPDATE""",
                (account_id,),
            )
            previous = cur.fetchone()[0]
            if sequence <= previous:
                cur.execute(
                    """SELECT batch_digest FROM intraday_paper.fill_checkpoint_receipts_disposable
                       WHERE account_id=%s AND sequence=%s""",
                    (account_id, sequence),
                )
                receipt = cur.fetchone()
                if sequence == previous and receipt and receipt[0] == digest:
                    return "already_applied"
                raise CheckpointBlocked("stale_or_conflicting_replay")
            if sequence != previous + 1:
                raise CheckpointBlocked("sequence_gap")
            cur.execute(
                """INSERT INTO intraday_paper.fill_checkpoint_receipts_disposable
                   (account_id,sequence,batch_digest) VALUES (%s,%s,%s)""",
                (account_id, sequence, digest),
            )
            cur.execute(
                """UPDATE intraday_paper.fill_checkpoint_disposable
                   SET sequence=%s,fill_count=fill_count+1,updated_at=now()
                   WHERE account_id=%s""",
                (sequence, account_id),
            )
    return "advanced"
