"""PAPER protective-exit evidence coordinator (read-only, never an executor).

Combines independent terminal-order evidence and current owned-position
observation. It cannot infer flatness from order disappearance or a zero
position snapshot, and cannot certify an executable flatten controller.
"""
from intraday_exit_order_evidence import verify_terminal_orders,ExitOrderEvidenceBlocked
from intraday_exit_reconciliation_controller import reconcile,ExitReconciliationBlocked

class ProtectiveExitEvidenceBlocked(RuntimeError):
    pass

def review(*,get,broker_base,account_verified,expected_symbol,
           attributed_qty,owned_order_ids,expected_client_order_ids,
           state,previous_qty=None):
    if state not in ("cancel_unknown","cancel_confirmed","close_unknown"):
        raise ProtectiveExitEvidenceBlocked("invalid_recovery_state")
    if not isinstance(owned_order_ids,list) or not owned_order_ids:
        raise ProtectiveExitEvidenceBlocked("missing_owned_exit_orders")
    try:
        terminal=verify_terminal_orders(get=get,broker_base=broker_base,
            account_verified=account_verified,expected_symbol=expected_symbol,
            owned_order_ids=owned_order_ids,
            expected_client_order_ids=expected_client_order_ids)
        snapshot=reconcile(get=get,broker_base=broker_base,
            account_verified=account_verified,expected_symbol=expected_symbol,
            attributed_qty=attributed_qty,owned_order_ids=owned_order_ids,
            state=state,previous_qty=previous_qty)
    except (ExitOrderEvidenceBlocked,ExitReconciliationBlocked) as exc:
        raise ProtectiveExitEvidenceBlocked("protective_exit_evidence_unverified") from exc
    if snapshot["open_order_ids"]:
        raise ProtectiveExitEvidenceBlocked("owned_orders_still_open")
    if state=="cancel_confirmed" and not terminal["cancellation_verified"]:
        raise ProtectiveExitEvidenceBlocked("cancellation_not_terminal")
    return {
        "status":"READ_ONLY_PROTECTIVE_EXIT_REVIEW",
        "terminal_orders_verified":terminal["terminal_orders_verified"],
        "cancellation_verified":terminal["cancellation_verified"],
        "observed_qty":snapshot["observed_qty"],
        "fill_history_certified":False,
        "position_flat_verified":False,
        "executable_flatten_controller_verified":False,
        "requires_manual_reconciliation":True,
        "retry_cancel":False,"retry_close":False,
        "execution_enabled":False,"broker_writes":0,"database_writes":0,
    }
