"""Conservative GET-only risk exposure diagnostics; never certifies portfolio capacity."""
from decimal import Decimal, InvalidOperation


def positive(value):
    try:
        x = Decimal(str(value))
        return x if x.is_finite() and x > 0 else None
    except (ValueError, TypeError, InvalidOperation):
        return None


def exposure_diagnostic(positions, orders, equity):
    """Count computable stock stop-to-entry risk; keep all approval gates closed.

    A stop order is only a potential exit, not guaranteed execution at its trigger.
    Entry-to-stop estimates exclude gaps, slippage, commissions, order reservations,
    duplicate bracket legs and uncovered quantities.
    """
    if not isinstance(positions, list) or not isinstance(orders, list):
        raise ValueError("Malformed portfolio inventory")
    if any(not isinstance(x, dict) for x in positions + orders):
        raise ValueError("Malformed portfolio entries")
    eq = positive(equity)
    if eq is None:
        raise ValueError("Unverified equity")
    estimated = Decimal("0")
    computable = 0
    unpriced = 0
    for p in positions:
        if p.get("asset_class") != "us_equity":
            unpriced += 1
            continue
        qty = positive(p.get("qty"))
        entry = positive(p.get("avg_entry_price"))
        symbol = p.get("symbol")
        if qty is None or entry is None or not isinstance(symbol, str) or not symbol:
            unpriced += 1
            continue
        stops = [o for o in orders if o.get("symbol") == symbol
                 and o.get("side") == "sell" and o.get("type") == "stop"]
        if len(stops) != 1 or positive(stops[0].get("qty")) != qty:
            unpriced += 1
            continue
        stop = positive(stops[0].get("stop_price"))
        if stop is None:
            unpriced += 1
            continue
        estimated += max(entry - stop, Decimal("0")) * qty
        computable += 1
    return {"stock_positions_with_simple_stop_estimate": computable,
            "positions_without_simple_stop_estimate": unpriced,
            "simple_entry_to_stop_estimate_exceeds_6pct_equity": estimated > eq * Decimal("0.06"),
            "simple_entry_to_stop_estimate_computed": computable > 0,
            "estimated_risk_is_complete": False,
            "portfolio_risk_verified": False,
            "pending_order_reservations_verified": False,
            "execution_ready": False}
