"""Read-only stop coverage reconciliation. Aggregate diagnostics only.

This is quantity coverage, NOT confirmation of exit linkage or execution.
"""
from decimal import Decimal, InvalidOperation

def positive(value):
    try:
        v=Decimal(str(value))
        return v if v.is_finite() and v>0 else None
    except (InvalidOperation,ValueError,TypeError):
        return None

def stop_coverage_diagnostic(positions, orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Invalid inventory")
    covered=0
    partial=0
    uncovered=0
    oversubscribed=0
    ambiguous=0
    for p in positions:
        if p.get("asset_class")!="us_equity":
            ambiguous+=1
            continue
        raw=p.get("qty")
        try:
            q=Decimal(str(raw))
        except (InvalidOperation,ValueError,TypeError):
            ambiguous+=1
            continue
        symbol=p.get("symbol")
        if not q.is_finite() or q==0 or not isinstance(symbol,str) or not symbol:
            ambiguous+=1
            continue
        side="sell" if q>0 else "buy"
        relevant=[o for o in orders if o.get("symbol")==symbol and o.get("type") in ("stop","stop_limit","trailing_stop")]
        if any(o.get("side")!=side or positive(o.get("qty")) is None for o in relevant):
            ambiguous+=1
            continue
        total=sum((positive(o.get("qty")) for o in relevant),Decimal("0"))
        if total==0:
            uncovered+=1
        elif total<abs(q):
            partial+=1
        elif total>abs(q):
            oversubscribed+=1
        else:
            covered+=1
    return {"equity_positions_stop_quantity_matched_count":covered,
            "equity_positions_partially_stop_covered_count":partial,
            "equity_positions_without_stop_count":uncovered,
            "equity_positions_oversubscribed_stop_count":oversubscribed,
            "positions_stop_coverage_ambiguous_count":ambiguous,
            "stop_order_linkage_verified":False,
            "stop_fills_guaranteed":False,
            "portfolio_risk_verified":False,
            "execution_ready":False}
