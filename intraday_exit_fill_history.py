"""Read-only PAPER exit fill ledger cross-check.

Requires an independently complete, ordered fill snapshot. This is a consistency
check, NOT proof of account-wide attribution or permission to submit orders.
"""
from decimal import Decimal, InvalidOperation

class ExitFillBlocked(RuntimeError):
    pass

def amount(value, *, positive=False):
    try:
        q=Decimal(str(value))
    except (TypeError,ValueError,InvalidOperation) as exc:
        raise ExitFillBlocked("invalid_quantity") from exc
    if not q.is_finite() or q<0 or (positive and q==0):
        raise ExitFillBlocked("invalid_quantity")
    return q

def reconcile_exit_fills(*,broker_base,account_verified,history_complete,
                         expected_symbol,owned_orders,fill_events,
                         starting_qty,observed_qty):
    if broker_base!="https://paper-api.alpaca.markets" or account_verified is not True or history_complete is not True:
        raise ExitFillBlocked("paper_account_or_history_unverified")
    if not isinstance(expected_symbol,str) or not expected_symbol or not isinstance(owned_orders,list) or not owned_orders:
        raise ExitFillBlocked("invalid_owned_orders")
    if not isinstance(fill_events,list):
        raise ExitFillBlocked("invalid_fill_events")
    opening=amount(starting_qty)
    current=amount(observed_qty)
    if current>opening:
        raise ExitFillBlocked("position_increase_unattributed")
    ledger={}
    for order in owned_orders:
        if not isinstance(order,dict) or not isinstance(order.get("id"),str) or not order["id"] or not isinstance(order.get("client_order_id"),str) or not order["client_order_id"].startswith("intraday-"):
            raise ExitFillBlocked("invalid_order_identity")
        if order.get("symbol")!=expected_symbol or order.get("side")!="sell":
            raise ExitFillBlocked("unowned_or_wrong_side_order")
        if order["id"] in ledger:
            raise ExitFillBlocked("duplicate_order")
        total=amount(order.get("filled_qty"))
        amount(order.get("qty"),positive=True)
        if total>amount(order["qty"]):
            raise ExitFillBlocked("overfilled_order")
        ledger[order["id"]]=(order["client_order_id"],total)
    seen=set()
    totals={order_id:Decimal("0") for order_id in ledger}
    for event in fill_events:
        if not isinstance(event,dict) or not isinstance(event.get("event_id"),str) or not event["event_id"] or event["event_id"] in seen:
            raise ExitFillBlocked("missing_or_duplicate_fill_event")
        seen.add(event["event_id"])
        oid=event.get("order_id")
        if oid not in ledger or event.get("client_order_id")!=ledger[oid][0] or event.get("symbol")!=expected_symbol or event.get("side")!="sell":
            raise ExitFillBlocked("fill_identity_or_side_mismatch")
        totals[oid]+=amount(event.get("qty"),positive=True)
    if any(totals[oid]!=ledger[oid][1] for oid in ledger):
        raise ExitFillBlocked("order_filled_quantity_mismatch")
    sold=sum(totals.values(),Decimal("0"))
    if opening-sold!=current:
        raise ExitFillBlocked("position_delta_mismatch")
    return {"exit_fill_consistent":True,"observed_sell_qty":str(sold),
            "observed_remaining_qty":str(current),"fill_event_count":len(seen),
            "account_history_certified":False,"flat_verified":False,
            "execution_enabled":False,"broker_writes":0,"retry_close":False}
