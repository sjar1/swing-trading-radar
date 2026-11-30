"""Read-only durable protective-exit recovery coordinator for PAPER.

Combines a durable journal observation with independent terminal-order and
position snapshots. Never persists transitions or issues cancel/close calls.
"""
from intraday_paper_protective_exit_evidence import review as review_exit,ProtectiveExitEvidenceBlocked
PAPER="https://paper-api.alpaca.markets"
class DurableExitReviewBlocked(RuntimeError):pass

def inspect(*,read_exit,get,broker_base,account_verified,exit_id,
            expected_symbol,attributed_qty,owned_order_ids,
            expected_client_order_ids,previous_qty=None):
    if broker_base!=PAPER or account_verified is not True or not callable(read_exit) or not callable(get):
        raise DurableExitReviewBlocked("paper_readers_unverified")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise DurableExitReviewBlocked("invalid_exit_id")
    try:row=read_exit(exit_id)
    except Exception as exc:raise DurableExitReviewBlocked("durable_exit_read_failed") from exc
    if not isinstance(row,(tuple,list)) or len(row)!=2:
        raise DurableExitReviewBlocked("invalid_durable_exit_record")
    state,version=row
    if state not in ("cancel_unknown","cancel_confirmed","close_unknown") or type(version) is not int or version<0:
        raise DurableExitReviewBlocked("exit_state_requires_manual_review")
    try:
        observed=review_exit(get=get,broker_base=broker_base,
            account_verified=account_verified,expected_symbol=expected_symbol,
            attributed_qty=attributed_qty,owned_order_ids=owned_order_ids,
            expected_client_order_ids=expected_client_order_ids,
            state=state,previous_qty=previous_qty)
    except ProtectiveExitEvidenceBlocked as exc:
        raise DurableExitReviewBlocked("protective_exit_observation_ambiguous") from exc
    return {"status":"DURABLE_EXIT_READ_ONLY_OBSERVED",
            "durable_state":state,"durable_version":version,
            "terminal_orders_verified":observed["terminal_orders_verified"],
            "cancellation_verified":observed["cancellation_verified"],
            "observed_qty":observed["observed_qty"],
            "manual_reconciliation_required":True,
            "position_flat_verified":False,
            "fill_history_certified":False,
            "account_exclusive_use_verified":False,
            "executable_flatten_controller_verified":False,
            "retry_cancel":False,"retry_close":False,
            "safe_to_trade":False,"execution_enabled":False,
            "broker_writes":0,"database_writes":0}
