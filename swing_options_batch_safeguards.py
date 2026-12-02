"""Conservative read-only cross-checks; diagnostics never approve orders."""
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

def dec(value):
    try:
        x=Decimal(str(value))
        return x if x.is_finite() else None
    except (ValueError,TypeError,InvalidOperation):
        return None

def order_remaining_diagnostic(orders):
    if not isinstance(orders,list) or any(not isinstance(o,dict) for o in orders):
        raise ValueError("Invalid orders")
    partial=invalid=zero=0
    for o in orders:
        qty=dec(o.get("qty"))
        filled=dec(o.get("filled_qty","0"))
        if qty is None or qty<=0 or filled is None or filled<0 or filled>qty:
            invalid+=1
        elif filled==qty:
            zero+=1
        elif filled>0:
            partial+=1
    return {"open_orders_partially_filled_count":partial,
            "open_orders_invalid_remaining_quantity_count":invalid,
            "open_orders_zero_remaining_quantity_count":zero,
            "pending_order_reservations_verified":False,
            "execution_ready":False}

def option_contract_diagnostic(contracts, underlying, now):
    if not isinstance(contracts,list) or not isinstance(underlying,str) or not underlying or not isinstance(now,datetime) or now.tzinfo is None:
        raise ValueError("Invalid contract inputs")
    if any(not isinstance(c,dict) for c in contracts):
        raise ValueError("Invalid contracts")
    invalid_type=invalid_expiry=outside=wrong_underlying=unknown_multiplier=0
    for c in contracts:
        if c.get("type") not in ("call","put"):
            invalid_type+=1
        try:
            expiry=date.fromisoformat(c["expiration_date"])
            days=(expiry-now.astimezone(timezone.utc).date()).days
            if not 30<=days<=60:
                outside+=1
        except (KeyError,ValueError,TypeError):
            invalid_expiry+=1
        if c.get("underlying_symbol")!=underlying:
            wrong_underlying+=1
        multiplier=dec(c.get("size"))
        if multiplier!=100:
            unknown_multiplier+=1
    return {"contracts_invalid_option_type_count":invalid_type,
            "contracts_invalid_expiry_count":invalid_expiry,
            "contracts_outside_30_60_dte_count":outside,
            "contracts_underlying_unverified_count":wrong_underlying,
            "contracts_standard_multiplier_unverified_count":unknown_multiplier,
            "contract_eligibility_verified":False,
            "execution_ready":False}

def risk_gate_summary(result):
    if not isinstance(result,dict):
        raise ValueError("Invalid audit result")
    required=("portfolio_risk_verified","pending_order_reservations_verified",
              "existing_options_allocation_verified","strategy_signal_verified",
              "exit_controls_verified","options_market_session_verified",
              "open_orders_completeness_verified","contract_eligibility_verified")
    blockers=[k for k in required if result.get(k) is not True]
    return {"readiness_blocker_count":len(blockers),
            "readiness_blocker_categories":blockers,
            "execution_ready":False,
            "orders_enabled":False}
