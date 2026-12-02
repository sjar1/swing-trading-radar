"""Conservative GET-only stock stop-to-entry risk diagnostic.

Computable is an illustrative estimate only; no order linkage or risk certification.
"""
from decimal import Decimal,InvalidOperation

def positive(value):
    try:
        x=Decimal(str(value))
        return x if x.is_finite() and x>0 else None
    except (ValueError,TypeError,InvalidOperation):
        return None

def nonnegative(value):
    try:
        x=Decimal(str(value))
        return x if x.is_finite() and x>=0 else None
    except (ValueError,TypeError,InvalidOperation):
        return None

def exposure_diagnostic(positions,orders,equity):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Malformed portfolio inventory")
    eq=positive(equity)
    if eq is None:
        raise ValueError("Unverified equity")
    estimated=Decimal("0")
    computable=unpriced=0
    for p in positions:
        symbol=p.get("symbol")
        qty=positive(p.get("qty"))
        entry=positive(p.get("avg_entry_price"))
        if (p.get("asset_class")!="us_equity" or qty is None or entry is None
                or not isinstance(symbol,str) or not symbol
                or sum(x.get("symbol")==symbol for x in positions)!=1):
            unpriced+=1
            continue
        stops=[o for o in orders if o.get("symbol")==symbol and o.get("type") in ("stop","stop_limit","trailing_stop")]
        if len(stops)!=1:
            unpriced+=1
            continue
        o=stops[0]
        if (o.get("type")!="stop" or o.get("side")!="sell"
                or o.get("asset_class","us_equity")!="us_equity"
                or o.get("order_class","simple")!="simple" or o.get("legs")
                or o.get("parent_order_id")):
            unpriced+=1
            continue
        oq=positive(o.get("qty"))
        filled=nonnegative(o.get("filled_qty","0"))
        stop=positive(o.get("stop_price"))
        if (oq is None or filled is None or filled>oq or oq-filled!=qty
                or stop is None or stop>=entry):
            unpriced+=1
            continue
        estimated+=(entry-stop)*qty
        computable+=1
    return {"stock_positions_with_simple_stop_estimate":computable,
            "positions_without_simple_stop_estimate":unpriced,
            "simple_entry_to_stop_estimate_exceeds_6pct_equity":estimated>eq*Decimal("0.06"),
            "simple_entry_to_stop_estimate_computed":computable>0,
            "estimated_risk_is_complete":False,
            "portfolio_risk_verified":False,
            "pending_order_reservations_verified":False,
            "execution_ready":False}
