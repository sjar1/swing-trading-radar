"""Read-only open-order integrity and risk-estimate exclusions."""
from decimal import Decimal, InvalidOperation

def numeric(v):
    try:
        d=Decimal(str(v))
        return d if d.is_finite() else None
    except (InvalidOperation,TypeError,ValueError):
        return None

def open_order_integrity(orders):
    if not isinstance(orders,list) or any(not isinstance(o,dict) for o in orders):
        raise ValueError("Malformed orders")
    non_open=invalid_side=invalid_tif=invalid_limit=invalid_stop=unreconciled=0
    known_open={"new","accepted","pending_new","partially_filled","accepted_for_bidding","held","stopped","calculated","pending_replace","pending_cancel"}
    for o in orders:
        if o.get("status") not in known_open:
            non_open+=1
        if o.get("side") not in ("buy","sell"):
            invalid_side+=1
        if o.get("time_in_force") not in ("day","gtc","opg","cls","ioc","fok"):
            invalid_tif+=1
        kind=o.get("type")
        if kind in ("limit","stop_limit"):
            price=numeric(o.get("limit_price"))
            if price is None or price<=0:
                invalid_limit+=1
        if kind in ("stop","stop_limit"):
            price=numeric(o.get("stop_price"))
            if price is None or price<=0:
                invalid_stop+=1
        if o.get("order_class") in ("bracket","oco","oto") or o.get("legs") or o.get("parent_order_id"):
            unreconciled+=1
    return {"open_orders_unexpected_status_count":non_open,
            "open_orders_invalid_side_count":invalid_side,
            "open_orders_unknown_time_in_force_count":invalid_tif,
            "open_orders_invalid_limit_price_count":invalid_limit,
            "open_orders_invalid_stop_price_count":invalid_stop,
            "open_orders_grouped_or_linked_unreconciled_count":unreconciled,
            "open_order_integrity_verified":False,
            "pending_order_reservations_verified":False,
            "execution_ready":False}

def stock_order_overlap_diagnostic(positions,orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Malformed inventory")
    symbols={p.get("symbol") for p in positions if p.get("asset_class")=="us_equity" and isinstance(p.get("symbol"),str) and p.get("symbol")}
    buy_overlap=sell_without_position=unknown=0
    for o in orders:
        if o.get("asset_class")!="us_equity":
            continue
        symbol=o.get("symbol")
        if not isinstance(symbol,str) or not symbol or o.get("side") not in ("buy","sell"):
            unknown+=1
        elif o.get("side")=="buy" and symbol in symbols:
            buy_overlap+=1
        elif o.get("side")=="sell" and symbol not in symbols:
            sell_without_position+=1
    return {"stock_buy_orders_overlapping_existing_position_count":buy_overlap,
            "stock_sell_orders_without_visible_position_count":sell_without_position,
            "stock_orders_missing_symbol_or_side_count":unknown,
            "order_position_linkage_verified":False,
            "execution_ready":False}
