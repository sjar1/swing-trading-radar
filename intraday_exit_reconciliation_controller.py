"""Read-only PAPER exit reconciliation; no broker order submission.

An open-order snapshot alone cannot prove cancellation or fills. This
controller only recommends a state-machine event; it never persists it.
"""
from decimal import Decimal, InvalidOperation
from intraday_exit_snapshot_guard import verify, SnapshotBlocked

class ExitReconciliationBlocked(RuntimeError):
    pass

def reconcile(*,get,broker_base,account_verified,expected_symbol,
              attributed_qty,owned_order_ids,state,previous_qty=None):
    if broker_base!="https://paper-api.alpaca.markets" or account_verified is not True or not callable(get):
        raise ExitReconciliationBlocked("paper_reader_not_verified")
    if state not in ("planned","cancel_unknown","cancel_confirmed","close_unknown"):
        raise ExitReconciliationBlocked("terminal_or_invalid_state")
    try:
        orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
    except Exception as exc:
        raise ExitReconciliationBlocked("broker_read_ambiguous_no_retry") from exc
    if not isinstance(orders,list) or len(orders)>=500:
        raise ExitReconciliationBlocked("orders_snapshot_incomplete")
    try:
        evidence=verify(orders=orders,positions=positions,owned_ids=owned_order_ids,
                        expected_symbol=expected_symbol,expected_qty=attributed_qty)
        qty=Decimal(evidence["qty"])
        if previous_qty is not None:
            previous=Decimal(str(previous_qty))
            if not previous.is_finite() or previous<qty:
                raise ExitReconciliationBlocked("position_increase_or_invalid_previous")
    except (SnapshotBlocked,InvalidOperation,ValueError,TypeError) as exc:
        raise ExitReconciliationBlocked("position_or_ownership_unverified") from exc
    event=None
    reason="observation_only"
    if state in ("planned","cancel_unknown") and not evidence["open_order_ids"]:
        # Order absence is not evidence of a confirmed cancellation.
        reason="order_absence_requires_terminal_order_status"
    elif previous_qty is not None and qty<previous:
        # Detect quantity reductions before generic close-readiness reasons.
        # Position snapshots alone do not establish fill attribution.
        reason="partial_fill_requires_fill_history"
    elif state=="cancel_confirmed" and qty>0:
        reason="close_requires_separate_explicit_authorization"
    elif state=="close_unknown" and qty==0 and not evidence["open_order_ids"]:
        # Position snapshot is insufficient for fill attribution.
        reason="flat_snapshot_requires_fill_history"
    return {"state":state,"suggested_event":event,"reason":reason,
            "observed_qty":str(qty),"open_order_ids":evidence["open_order_ids"],
            "broker_writes":0,"execution_enabled":False,
            "retry_cancel":False,"retry_close":False}
