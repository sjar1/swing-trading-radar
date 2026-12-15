"""Read-only order/fill/position consistency across a bounded PAPER window.

This is diagnostic evidence, NOT certification of account-wide history,
exclusive account use, ownership of net positions, or broker execution.
"""
from decimal import Decimal, InvalidOperation
class FillAttributionBlocked(RuntimeError):
    pass
PAPER="https://paper-api.alpaca.markets"

def inspect(*,broker_base,account_verified,window_pages_complete,
            owned_orders,fill_events,positions,expected_symbol):
    if broker_base!=PAPER or account_verified is not True or window_pages_complete is not True:
        raise FillAttributionBlocked("paper_window_unverified")
    if not isinstance(owned_orders,list) or not isinstance(fill_events,list) or not isinstance(positions,list) or not isinstance(expected_symbol,str) or not expected_symbol:
        raise FillAttributionBlocked("invalid_evidence")
    if len(positions)>1:
        raise FillAttributionBlocked("multiple_net_positions")
    ledger={}
    clients=set()
    for order in owned_orders:
        if not isinstance(order,dict) or not isinstance(order.get("id"),str) or not order["id"] or not isinstance(order.get("client_order_id"),str) or not order["client_order_id"].startswith("intraday-") or order.get("symbol")!=expected_symbol or order.get("side") not in ("buy","sell"):
            raise FillAttributionBlocked("invalid_owned_order")
        if order["id"] in ledger or order["client_order_id"] in clients:
            raise FillAttributionBlocked("duplicate_order_identity")
        clients.add(order["client_order_id"])
        try:
            qty=Decimal(str(order["qty"]))
            filled=Decimal(str(order["filled_qty"]))
        except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
            raise FillAttributionBlocked("invalid_order_quantity") from exc
        if not qty.is_finite() or not filled.is_finite() or qty<=0 or filled<0 or filled>qty:
            raise FillAttributionBlocked("invalid_order_quantity")
        ledger[order["id"]]=(order["client_order_id"],order["side"],filled)
    totals={oid:Decimal(0) for oid in ledger}
    seen=set()
    for event in fill_events:
        if not isinstance(event,dict) or not isinstance(event.get("event_id"),str) or not event["event_id"] or event["event_id"] in seen:
            raise FillAttributionBlocked("duplicate_or_invalid_fill")
        seen.add(event["event_id"])
        oid=event.get("order_id")
        if oid not in ledger or event.get("client_order_id")!=ledger[oid][0] or event.get("side")!=ledger[oid][1] or event.get("symbol")!=expected_symbol:
            raise FillAttributionBlocked("foreign_or_mismatched_fill")
        try:
            qty=Decimal(str(event["qty"]))
        except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
            raise FillAttributionBlocked("invalid_fill_quantity") from exc
        if not qty.is_finite() or qty<=0:
            raise FillAttributionBlocked("invalid_fill_quantity")
        totals[oid]+=qty
    if any(totals[oid]!=ledger[oid][2] for oid in ledger):
        raise FillAttributionBlocked("order_fill_totals_disagree")
    net=sum((qty if ledger[oid][1]=="buy" else -qty for oid,qty in totals.items()),Decimal(0))
    if net<0:
        raise FillAttributionBlocked("negative_strategy_window_delta")
    if positions:
        p=positions[0]
        if not isinstance(p,dict) or p.get("symbol")!=expected_symbol or p.get("side")!="long":
            raise FillAttributionBlocked("net_position_identity_mismatch")
        try:
            observed=Decimal(str(p["qty"]))
        except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
            raise FillAttributionBlocked("invalid_net_position_qty") from exc
        if not observed.is_finite() or observed<=0:
            raise FillAttributionBlocked("invalid_net_position_qty")
    else:
        observed=Decimal(0)
    # Net position equality is informative, not attribution: the bounded
    # window may exclude opening fills or contain another strategy's activity.
    return {"status":"BOUNDED_WINDOW_CONSISTENT",
            "strategy_window_net_qty":str(net),
            "observed_account_net_qty":str(observed),
            "net_quantity_matches":net==observed,
            "fill_count":len(seen),"order_count":len(ledger),
            "account_history_complete":False,
            "account_exclusive_use_verified":False,
            "position_attribution_certified":False,"flat_verified":False,
            "safe_to_trade":False,"execution_enabled":False,
            "broker_writes":0,"database_writes":0}
