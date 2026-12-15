"""Fail-closed PAPER protective-exit execution rehearsal.

Models durable-before-network ordering with an injected, explicitly inert
transport. This module NEVER invokes broker cancel/close methods. It is not
an executable flatten controller and cannot authorize production orders.
"""
from intraday_paper_protective_exit_evidence import review,ProtectiveExitEvidenceBlocked

class ExitRehearsalBlocked(RuntimeError):
    pass

PAPER="https://paper-api.alpaca.markets"

def rehearse(*,get,broker_base,account_verified,expected_symbol,
             attributed_qty,owned_order_ids,expected_client_order_ids,
             state,history_complete,account_exclusive_use_verified,
             durable_attempt_observed):
    # All evidence is read-only. The durable marker must already have been
    # observed; no database write or broker call is made by this coordinator.
    if broker_base!=PAPER or account_verified is not True:
        raise ExitRehearsalBlocked("paper_account_unverified")
    if history_complete is not True or account_exclusive_use_verified is not True:
        raise ExitRehearsalBlocked("history_or_exclusivity_unverified")
    if durable_attempt_observed is not True:
        raise ExitRehearsalBlocked("durable_attempt_unverified")
    if state not in ("cancel_unknown","close_unknown"):
        raise ExitRehearsalBlocked("action_not_durably_unknown")
    try:
        evidence=review(get=get,broker_base=broker_base,
            account_verified=account_verified,expected_symbol=expected_symbol,
            attributed_qty=attributed_qty,owned_order_ids=owned_order_ids,
            expected_client_order_ids=expected_client_order_ids,state=state)
    except ProtectiveExitEvidenceBlocked as exc:
        raise ExitRehearsalBlocked("exit_evidence_unverified") from exc
    return {
        "status":"PAPER_EXIT_REHEARSAL_READ_ONLY",
        "durable_attempt_observed":True,
        "terminal_orders_verified":evidence["terminal_orders_verified"],
        "cancellation_verified":evidence["cancellation_verified"],
        "fill_history_certified":False,
        "flat_verified":False,
        "flatten_executor_verified":False,
        "manual_reconciliation_required":True,
        "retry_cancel":False,"retry_close":False,
        "execution_enabled":False,"broker_writes":0,"database_writes":0,
    }
