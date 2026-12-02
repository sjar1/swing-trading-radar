"""Fail-closed options exposure classification; GET-only inventory, aggregate output."""
from decimal import Decimal, InvalidOperation

def positive(v):
    try:
        x=Decimal(str(v))
        return x if x.is_finite() and x>0 else None
    except (InvalidOperation,TypeError,ValueError):
        return None

def options_exposure_diagnostic(positions, orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Malformed options inventory")
    option_positions=[p for p in positions if p.get("asset_class")=="us_option"]
    option_orders=[o for o in orders if o.get("asset_class")=="us_option"]
    long_positions=0
    short_or_unknown=0
    estimated_long_premium=Decimal("0")
    for p in option_positions:
        qty=positive(p.get("qty"))
        cost=positive(p.get("avg_entry_price"))
        multiplier=positive(p.get("multiplier"))
        # Alpaca option position avg_entry_price may be quoted per contract or
        # per share depending on API representation. Do not infer units.
        if qty is not None and p.get("side")=="long":
            long_positions+=1
        else:
            short_or_unknown+=1
        # Deliberately do not compute premium without verified price units.
    return {"existing_long_option_positions_count":long_positions,
            "existing_short_or_unclassified_option_positions_count":short_or_unknown,
            "pending_option_orders_count":len(option_orders),
            "option_positions_with_unverified_price_units_count":len(option_positions),
            "option_orders_without_verified_reservations_count":len(option_orders),
            "existing_options_allocation_verified":False,
            "pending_order_reservations_verified":False,
            "portfolio_risk_verified":False,
            "execution_ready":False}
