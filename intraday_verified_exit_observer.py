"""Strict read-only PAPER exit observation, with single-symbol ownership guard.

This adapter has no broker write capability. A plan is not permission to
cancel or close orders; account and fill-history evidence must be verified
independently by the caller.
"""
from intraday_exit_snapshot_guard import verify,SnapshotBlocked
from intraday_protective_exit_protocol import decide

class VerifiedExitBlocked(RuntimeError):
    pass

def observe_verified(*,get,broker_base,account_verified,expected_symbol,
                     attributed_qty,owned_order_ids,phase,
                     cancel_confirmed=False,close_confirmed=False):
    if broker_base!="https://paper-api.alpaca.markets" or account_verified is not True or not callable(get):
        raise VerifiedExitBlocked("paper_reader_not_verified")
    try:
        orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
    except Exception as exc:
        raise VerifiedExitBlocked("broker_read_ambiguous_no_retry") from exc
    if not isinstance(orders,list) or len(orders)>=500:
        raise VerifiedExitBlocked("orders_snapshot_incomplete")
    try:
        evidence=verify(orders=orders,positions=positions,
            owned_ids=owned_order_ids,expected_symbol=expected_symbol,
            expected_qty=attributed_qty)
    except SnapshotBlocked as exc:
        raise VerifiedExitBlocked("exit_snapshot_unverified") from exc
    result=decide(phase=phase,position_qty=evidence["qty"],
        open_order_ids=evidence["open_order_ids"],
        owned_order_ids=owned_order_ids,cancel_confirmed=cancel_confirmed,
        close_confirmed=close_confirmed,broker_snapshot_complete=True,
        account_verified=True)
    return {**result,"source":"verified_paper_read_only_snapshot",
            "symbol":expected_symbol,"broker_writes":0,"execution_enabled":False}
