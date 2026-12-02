"""Aggregate-only pending-order diagnostics; no execution approval or order writes."""
from decimal import Decimal, InvalidOperation

def positive(value):
    try:
        v = Decimal(str(value))
        return v if v.is_finite() and v > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None

def pending_order_diagnostic(orders, equity):
    if not isinstance(orders, list) or any(not isinstance(o, dict) for o in orders):
        raise ValueError("Invalid orders")
    eq = positive(equity)
    if eq is None:
        raise ValueError("Invalid equity")
    estimated = Decimal("0")
    priced = 0
    unpriced = 0
    for order in orders:
        # Only a simple, unfilled, ungrouped long-equity buy limit has a
        # meaningful standalone notional estimate. Not a broker reservation.
        if order.get("asset_class") != "us_equity" or order.get("side") != "buy" or order.get("type") != "limit" or order.get("order_class", "simple") != "simple" or order.get("legs"):
            unpriced += 1
            continue
        qty = positive(order.get("qty"))
        filled = order.get("filled_qty", "0")
        try:
            filled = Decimal(str(filled))
        except (InvalidOperation, ValueError, TypeError):
            unpriced += 1
            continue
        price = positive(order.get("limit_price"))
        if qty is None or price is None or not filled.is_finite() or filled < 0 or filled > qty:
            unpriced += 1
            continue
        estimated += (qty - filled) * price
        priced += 1
    return {"pending_simple_buy_limits_priced_count": priced,
            "pending_orders_unpriced_count": unpriced,
            "pending_simple_buy_limit_notional_over_10pct_equity": estimated > eq * Decimal("0.10"),
            "pending_order_reservations_verified": False,
            "pending_order_notional_is_risk": False,
            "execution_ready": False}
