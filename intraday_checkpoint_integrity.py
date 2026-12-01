"""Read-only checkpoint/receipt integrity verification for disposable recovery tests.

This verifier intentionally does not repair state or authorize execution.
"""
import hashlib


class CheckpointIntegrityBlocked(ValueError):
    pass


def verify_checkpoint_history(conn, account_id):
    if not isinstance(account_id, str) or not account_id.strip():
        raise CheckpointIntegrityBlocked("invalid_account")
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """SELECT sequence, fill_count
                   FROM intraday_paper.fill_checkpoint_disposable
                   WHERE account_id=%s FOR SHARE""",
                (account_id,),
            )
            checkpoint = cur.fetchone()
            cur.execute(
                """SELECT sequence, batch_digest
                   FROM intraday_paper.fill_checkpoint_receipts_disposable
                   WHERE account_id=%s ORDER BY sequence""",
                (account_id,),
            )
            receipts = cur.fetchall()
    if checkpoint is None:
        if receipts:
            raise CheckpointIntegrityBlocked("orphan_receipts")
        return {"status": "empty", "sequence": 0, "execution_enabled": False}
    sequence, count = checkpoint
    if sequence != count:
        raise CheckpointIntegrityBlocked("checkpoint_count_mismatch")
    if len(receipts) != sequence:
        raise CheckpointIntegrityBlocked("receipt_count_mismatch")
    for expected, (actual, digest) in enumerate(receipts, 1):
        if actual != expected:
            raise CheckpointIntegrityBlocked("receipt_sequence_gap")
        if not isinstance(digest, str) or len(digest) != 64:
            raise CheckpointIntegrityBlocked("invalid_receipt_digest")
        try:
            int(digest, 16)
        except ValueError as exc:
            raise CheckpointIntegrityBlocked("invalid_receipt_digest") from exc
    return {"status": "consistent", "sequence": sequence, "execution_enabled": False}
