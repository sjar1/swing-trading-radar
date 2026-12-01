"""Fail-closed recovery readiness gate for isolated checkpoint evidence.

A passing gate only means checkpoint history is internally consistent; it never
authorizes order submission, production execution, or broker reconciliation.
"""
from intraday_checkpoint_integrity import (
    CheckpointIntegrityBlocked, verify_checkpoint_history,
)


def assess_recovery(conn, account_id, broker_reconciled=False, exits_verified=False,
                    durable_backup_verified=False, identity_verified=False):
    result = {
        "status": "blocked",
        "checkpoint_status": "unverified",
        "reasons": [],
        "execution_enabled": False,
        "entry_permitted": False,
        "certified": False,
    }
    try:
        checkpoint = verify_checkpoint_history(conn, account_id)
        result["checkpoint_status"] = checkpoint["status"]
    except (CheckpointIntegrityBlocked, ValueError) as exc:
        result["reasons"].append("checkpoint_integrity_failed")
        return result
    if checkpoint["status"] != "consistent":
        result["reasons"].append("checkpoint_history_not_established")
    if not broker_reconciled:
        result["reasons"].append("broker_reconciliation_missing")
    if not exits_verified:
        result["reasons"].append("protective_exits_unverified")
    if not durable_backup_verified:
        result["reasons"].append("durable_backup_unverified")
    if not identity_verified:
        result["reasons"].append("account_identity_unverified")
    if not result["reasons"]:
        # Evidence-only result. Production authorization is a separate control.
        result["status"] = "evidence_consistent"
    return result
