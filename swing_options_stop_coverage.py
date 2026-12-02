"""Fail-closed PAPER stop quantity diagnostic, not order linkage certification."""
from decimal import Decimal,InvalidOperation

def decimal_value(value):
    if isinstance(value, bool):
        return None
    try:
        n=Decimal(str(value))
        return n if n.is_finite() else None
    except (InvalidOperation,ValueError,TypeError):
        return None

def stop_coverage_diagnostic(positions,orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Invalid inventory")
    matched=partial=uncovered=oversubscribed=ambiguous=partially_filled_stops=grouped_stops=0
    for p in positions:
        if p.get("asset_class")!="us_equity":
            ambiguous+=1
            continue
        q=decimal_value(p.get("qty"))
        symbol=p.get("symbol")
        if q is None or q==0 or not isinstance(symbol,str) or not symbol:
            ambiguous+=1
            continue
        same=[x for x in positions if x.get("symbol")==symbol]
        if len(same)!=1:
            ambiguous+=1
            continue
        side="sell" if q>0 else "buy"
        relevant=[o for o in orders if o.get("symbol")==symbol and o.get("type") in ("stop","stop_limit","trailing_stop")]
        total=Decimal("0")
        invalid=False
        for o in relevant:
            if o.get("status") not in (None, "new", "accepted", "pending_new", "partially_filled", "accepted_for_bidding", "held"):
                invalid=True
                continue
            if o.get("type")=="trailing_stop":
                invalid=True
                continue
            if o.get("order_class","simple")!="simple" or o.get("legs") or o.get("parent_order_id"):
                grouped_stops+=1
                invalid=True
                continue
            if o.get("side")!=side or o.get("asset_class","us_equity")!="us_equity":
                invalid=True
                continue
            quantity=decimal_value(o.get("qty"))
            filled=decimal_value(o.get("filled_qty","0"))
            if quantity is None or quantity<=0 or filled is None or filled<0 or filled>quantity:
                invalid=True
                continue
            if filled>0:
                partially_filled_stops+=1
            remaining=quantity-filled
            if remaining<=0:
                invalid=True
                continue
            total+=remaining
        if invalid:
            ambiguous+=1
        elif total==0:
            uncovered+=1
        elif total<abs(q):
            partial+=1
        elif total>abs(q):
            oversubscribed+=1
        else:
            matched+=1
    return {"equity_positions_stop_quantity_matched_count":matched,
            "equity_positions_partially_stop_covered_count":partial,
            "equity_positions_without_stop_count":uncovered,
            "equity_positions_oversubscribed_stop_count":oversubscribed,
            "positions_stop_coverage_ambiguous_count":ambiguous,
            "partially_filled_stop_orders_count":partially_filled_stops,
            "grouped_or_linked_stop_orders_unreconciled_count":grouped_stops,
            "stop_order_linkage_verified":False,"stop_fills_guaranteed":False,
            "portfolio_risk_verified":False,"execution_ready":False}
