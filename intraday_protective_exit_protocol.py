"""Fail-closed protective-exit protocol simulator for isolated PAPER tests.

No Alpaca writes. A cancellation request is NOT a confirmed cancellation.
A close request is NOT a confirmed flat position. Recovery requires fresh
broker snapshots; partial fills and unknown outcomes remain blocked.
"""
from decimal import Decimal,InvalidOperation

class ExitProtocolBlocked(RuntimeError):
    pass

def qty(value):
    try:
        x=Decimal(str(value))
    except (TypeError,ValueError,InvalidOperation) as exc:
        raise ExitProtocolBlocked("invalid_quantity") from exc
    if not x.is_finite() or x<0:
        raise ExitProtocolBlocked("invalid_quantity")
    return x

def decide(*,phase,position_qty,open_order_ids,owned_order_ids,
           cancel_confirmed=False,close_confirmed=False,
           broker_snapshot_complete=False,account_verified=False):
    base={"execution_enabled":False,"broker_writes":0,"automatic_flatten_enabled":False,
          "retry_close":False,"retry_cancel":False}
    if account_verified is not True or broker_snapshot_complete is not True:
        return {**base,"next":"halt_and_reconcile","reason":"broker_evidence_incomplete"}
    if not isinstance(open_order_ids,list) or not isinstance(owned_order_ids,list):
        raise ExitProtocolBlocked("invalid_orders")
    if any(not isinstance(x,str) or not x for x in open_order_ids+owned_order_ids):
        raise ExitProtocolBlocked("invalid_order_identity")
    if len(set(open_order_ids))!=len(open_order_ids) or len(set(owned_order_ids))!=len(owned_order_ids):
        raise ExitProtocolBlocked("duplicate_order_identity")
    if not set(open_order_ids).issubset(set(owned_order_ids)):
        return {**base,"next":"halt_and_reconcile","reason":"unowned_open_order"}
    remaining=qty(position_qty)
    if phase=="initial":
        if open_order_ids:
            return {**base,"next":"plan_cancel_owned_orders","order_ids":list(open_order_ids)}
        if remaining:
            return {**base,"next":"plan_close_attributed_position","qty":str(remaining)}
        return {**base,"next":"verify_flat"}
    if phase=="cancel_requested":
        if cancel_confirmed is not True or open_order_ids:
            return {**base,"next":"halt_and_reconcile","reason":"cancellation_not_confirmed"}
        if remaining:
            return {**base,"next":"plan_close_attributed_position","qty":str(remaining)}
        return {**base,"next":"verify_flat"}
    if phase=="close_requested":
        if close_confirmed is not True or remaining or open_order_ids:
            return {**base,"next":"halt_and_reconcile","reason":"close_not_confirmed_flat"}
        return {**base,"next":"verified_flat"}
    if phase=="unknown":
        return {**base,"next":"halt_and_reconcile","reason":"ambiguous_broker_outcome"}
    raise ExitProtocolBlocked("invalid_exit_phase")
