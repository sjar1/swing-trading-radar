"""GET-only offline linked-order and stock protective-exit evidence audit.

No broker calls. Flat order lists cannot prove linked protection or fills.
"""
from swing_options_paper_portfolio_reconciliation import amount

STOP_TYPES={"stop","stop_limit","trailing_stop"}
ACTIVE={"new","accepted","pending_new","partially_filled","accepted_for_bidding","pending_cancel","pending_replace","held","stopped","suspended"}

def inspect_linked_protection(positions,orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {"protection_verified":False,"blockers":["invalid_inventory"],"orders_enabled":False,"execution_ready":False}
    blockers=[]
    symbols={}
    for p in positions:
        if p.get("asset_class")!="us_equity":
            continue
        symbol=p.get("symbol")
        qty=amount(p.get("qty"))
        if not isinstance(symbol,str) or not symbol or qty is None or qty==0:
            blockers.append("invalid_stock_position")
            continue
        if symbol in symbols:
            blockers.append("duplicate_stock_position")
        symbols[symbol]=qty
    stops={}
    grouped=0
    linked=0
    for o in orders:
        if o.get("status") not in ACTIVE:
            blockers.append("unknown_or_nonactive_order_in_open_snapshot")
            continue
        klass=o.get("order_class","simple")
        legs=o.get("legs")
        parent=o.get("parent_order_id")
        if klass in ("bracket","oco","oto") or parent or legs is not None:
            linked+=1
            blockers.append("linked_order_requires_broker_reconciliation")
        if klass not in ("simple","bracket","oco","oto"):
            blockers.append("unknown_order_class")
        if legs is not None:
            if not isinstance(legs,list):
                blockers.append("malformed_nested_legs")
            elif legs:
                grouped+=1
                blockers.append("nested_legs_not_flattened_or_verified")
        if o.get("type") not in STOP_TYPES:
            continue
        symbol=o.get("symbol")
        if not isinstance(symbol,str) or not symbol:
            blockers.append("stop_symbol_missing")
            continue
        if klass!="simple" or parent or legs is not None:
            continue
        qty=amount(o.get("qty"))
        filled=amount(o.get("filled_qty"))
        price=amount(o.get("stop_price"))
        if qty is None or filled is None or qty<=0 or filled<0 or filled>=qty:
            blockers.append("stop_remaining_quantity_unverified")
            continue
        if o.get("type") in ("stop","stop_limit") and (price is None or price<=0):
            blockers.append("stop_trigger_price_unverified")
        if o.get("type")=="trailing_stop":
            blockers.append("trailing_stop_trigger_not_fixed")
        stops.setdefault(symbol,[]).append((o,qty-filled))
    matched=uncovered=ambiguous=0
    for symbol,qty in symbols.items():
        group=stops.get(symbol,[])
        if not group:
            uncovered+=1
            blockers.append("stock_position_without_simple_stop")
            continue
        expected_side="sell" if qty>0 else "buy"
        if any(o.get("side")!=expected_side or o.get("asset_class")!="us_equity" for o,_ in group):
            blockers.append("stop_side_or_asset_class_mismatch")
            ambiguous+=1
            continue
        remaining=sum((n for _,n in group),start=amount("0"))
        if len(group)!=1:
            blockers.append("multiple_simple_stops_require_linkage_review")
            ambiguous+=1
        elif remaining!=abs(qty):
            blockers.append("stop_quantity_mismatch")
            ambiguous+=1
        else:
            matched+=1
    for symbol in stops:
        if symbol not in symbols:
            blockers.append("stop_without_visible_stock_position")
    # Even a matching simple stop is only a quantity observation, not guaranteed exit protection.
    blockers.append("stop_fill_and_order_linkage_not_guaranteed")
    return {
        "protection_verified":False,
        "blockers":sorted(set(blockers)),
        "stock_position_count":len(symbols),
        "stock_positions_with_matching_simple_stop_quantity":matched,
        "stock_positions_without_simple_stop":uncovered,
        "stock_positions_ambiguous_simple_stop":ambiguous,
        "linked_order_count":linked,
        "nested_nonempty_legs_count":grouped,
        "orders_enabled":False,"execution_ready":False,
        "not_an_order_authorization":True
    }
