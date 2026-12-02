"""Read-only portfolio inventory risk reconciliation diagnostics.

Conservative: reports evidence gaps; never authorizes options orders.
No HTTP, credentials, or broker mutations.
"""
from decimal import Decimal, InvalidOperation

def amount(value):
    if isinstance(value, bool):
        return None
    try:
        v=Decimal(str(value))
        return v if v.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None

ACTIVE={"new","accepted","pending_new","partially_filled","accepted_for_bidding",
        "pending_cancel","pending_replace","held","stopped","suspended"}

def reconcile_portfolio(account, positions, orders, *, inventory_complete=False,
                        nested_orders_verified=False, price_units_verified=False,
                        exit_protection_verified=False):
    blockers=[]
    if not isinstance(account,dict) or not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {"risk_reconciled":False,"blockers":["invalid_broker_inventory"],"orders_enabled":False,"execution_ready":False}
    equity=amount(account.get("equity"))
    if equity is None or equity<=0:
        blockers.append("equity_unverified")
    if inventory_complete is not True:
        blockers.append("inventory_completeness_unverified")
    if nested_orders_verified is not True:
        blockers.append("linked_order_structure_unverified")
    if price_units_verified is not True:
        blockers.append("price_units_unverified")
    if exit_protection_verified is not True:
        blockers.append("protective_exit_unverified")
    long_options=Decimal(0)
    pending_option_buy=Decimal(0)
    pending_stock_buy=Decimal(0)
    option_positions=0
    active_option_orders=0
    seen_orders=set()
    seen_positions=set()
    for p in positions:
        symbol=p.get("symbol")
        if not isinstance(symbol,str) or not symbol or symbol in seen_positions:
            blockers.append("invalid_or_duplicate_position")
        else:
            seen_positions.add(symbol)
        cls=p.get("asset_class")
        qty=amount(p.get("qty"))
        if cls not in ("us_equity","us_option") or qty is None or qty==0:
            blockers.append("unclassified_or_invalid_position")
            continue
        if cls=="us_option":
            option_positions+=1
            if qty<0:
                blockers.append("short_option_position_requires_defined_risk")
                continue
            price=amount(p.get("avg_entry_price"))
            multiplier=amount(p.get("multiplier"))
            if price is None or price<=0 or multiplier!=100:
                blockers.append("option_position_cost_or_multiplier_unverified")
            else:
                long_options+=qty*price*multiplier
    for o in orders:
        status=o.get("status")
        if status not in ACTIVE|{"filled","canceled","expired","rejected","replaced","done_for_day","calculated"}:
            blockers.append("unknown_order_status")
            continue
        if status not in ACTIVE:
            continue
        oid=o.get("id")
        if not isinstance(oid,str) or not oid or oid in seen_orders:
            blockers.append("duplicate_or_missing_active_order_id")
        else:
            seen_orders.add(oid)
        cls=o.get("asset_class")
        side=o.get("side")
        qty=amount(o.get("qty"))
        filled=amount(o.get("filled_qty"))
        if cls not in ("us_equity","us_option") or side not in ("buy","sell") or qty is None or filled is None or qty<=0 or filled<0 or filled>=qty:
            blockers.append("active_order_quantity_or_type_unverified")
            continue
        if status in ("pending_cancel","pending_replace"):
            blockers.append("unsettled_cancel_replace")
        if cls=="us_option":
            active_option_orders+=1
        if side!="buy":
            continue
        limit=amount(o.get("limit_price"))
        multiplier=Decimal(100) if cls=="us_option" else Decimal(1)
        if limit is None or limit<=0 or o.get("type")!="limit":
            blockers.append("pending_buy_order_cost_unverified")
            continue
        reservation=(qty-filled)*limit*multiplier
        if cls=="us_option":
            pending_option_buy+=reservation
        else:
            pending_stock_buy+=reservation
    if equity is not None and equity>0:
        if long_options+pending_option_buy>equity*Decimal("0.10"):
            blockers.append("options_allocation_above_ten_percent")
    return {
        "risk_reconciled":not blockers,
        "blockers":sorted(set(blockers)),
        "options_position_count":option_positions,
        "active_options_order_count":active_option_orders,
        "long_option_entry_premium_estimate":str(long_options),
        "pending_option_buy_limit_reservation":str(pending_option_buy),
        "pending_stock_buy_limit_reservation":str(pending_stock_buy),
        "estimates_are_not_certified_portfolio_risk":True,
        "orders_enabled":False,"execution_ready":False,
        "not_an_order_authorization":True
    }

def summarize_reconciliation(result):
    """Stable, redacted, offline evidence summary; never a trading permission."""
    if not isinstance(result, dict):
        return {"status": "BLOCKED", "blocker_count": 1,
                "blockers": ["invalid_reconciliation_result"],
                "orders_enabled": False, "execution_ready": False}
    raw_blockers = result.get("blockers")
    if not isinstance(raw_blockers, list) or any(not isinstance(x, str) or not x for x in raw_blockers):
        blockers = ["invalid_blocker_evidence"]
    else:
        blockers = list(raw_blockers)
    if result.get("risk_reconciled") is not True and not blockers:
        blockers = ["risk_not_reconciled"]
    if result.get("execution_ready") is not False or result.get("orders_enabled") is not False:
        blockers.append("execution_safety_invariant_failed")
    blockers = sorted(set(blockers))
    return {
        "status": "EVIDENCE_COMPLETE_NOT_AUTHORIZED" if not blockers and result.get("risk_reconciled") is True else "BLOCKED",
        "blocker_count": len(blockers),
        "blockers": blockers,
        "options_position_count": result.get("options_position_count", 0),
        "active_options_order_count": result.get("active_options_order_count", 0),
        "estimates_are_not_certified_portfolio_risk": True,
        "orders_enabled": False, "execution_ready": False
    }
