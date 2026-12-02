"""Offline options order lifecycle and emergency-stop diagnostics.

No Alpaca client, HTTP, cancellation or submission functionality. Unknown data blocks.
"""
from decimal import Decimal, InvalidOperation

ACTIVE = {"new", "accepted", "pending_new", "partially_filled", "accepted_for_bidding",
          "pending_cancel", "pending_replace", "held", "stopped", "suspended"}
TERMINAL = {"filled", "canceled", "expired", "rejected", "replaced", "done_for_day", "calculated"}

def number(value):
    try:
        result = Decimal(str(value))
        return result if result.is_finite() else None
    except (ValueError, TypeError, InvalidOperation):
        return None

def inspect_options_lifecycle(positions, orders, *, kill_switch_off=True,
                              snapshot_complete=False, recovery_confirmed=False):
    """Conservative diagnostic; never returns execution authority."""
    blockers = []
    if kill_switch_off is not True:
        blockers.append("kill_switch_not_confirmed_off")
    if snapshot_complete is not True:
        blockers.append("inventory_snapshot_not_complete")
    if recovery_confirmed is not True:
        blockers.append("restart_recovery_not_confirmed")
    if not isinstance(positions, list) or not isinstance(orders, list) or any(
        not isinstance(x, dict) for x in positions + orders
    ):
        return {"lifecycle_verified": False, "blockers": blockers + ["invalid_inventory"],
                "orders_enabled": False, "execution_ready": False}
    ids = set()
    active_by_symbol = {}
    position_by_symbol = {}
    partial = 0
    pending_transitions = 0
    for p in positions:
        if p.get("asset_class") != "us_option":
            continue
        symbol = p.get("symbol")
        qty = number(p.get("qty"))
        if not isinstance(symbol, str) or not symbol or qty is None or qty == 0:
            blockers.append("invalid_option_position")
            continue
        if symbol in position_by_symbol:
            blockers.append("duplicate_option_position")
        position_by_symbol[symbol] = qty
    for o in orders:
        if o.get("asset_class") != "us_option":
            continue
        order_id = o.get("id")
        if not isinstance(order_id, str) or not order_id or order_id in ids:
            blockers.append("missing_or_duplicate_order_id")
        else:
            ids.add(order_id)
        status = o.get("status")
        if status not in ACTIVE | TERMINAL:
            blockers.append("unknown_order_status")
            continue
        if status not in ACTIVE:
            continue
        symbol = o.get("symbol")
        qty = number(o.get("qty"))
        filled = number(o.get("filled_qty"))
        if not isinstance(symbol, str) or not symbol or qty is None or filled is None or qty <= 0 or filled < 0 or filled > qty:
            blockers.append("invalid_active_order_quantity")
            continue
        remaining = qty - filled
        if remaining == 0:
            blockers.append("active_order_without_remaining_quantity")
        if filled > 0:
            partial += 1
        if status in {"pending_cancel", "pending_replace"}:
            pending_transitions += 1
            blockers.append("unsettled_cancel_replace")
        if o.get("side") not in {"buy", "sell"}:
            blockers.append("unknown_order_side")
        active_by_symbol.setdefault(symbol, []).append((o, remaining))
    for symbol, group in active_by_symbol.items():
        buys = sum((remaining for o, remaining in group if o.get("side") == "buy"), Decimal(0))
        sells = sum((remaining for o, remaining in group if o.get("side") == "sell"), Decimal(0))
        if buys and sells:
            blockers.append("conflicting_active_orders")
        if sells:
            held = position_by_symbol.get(symbol)
            if held is None or held <= 0 or sells > held:
                blockers.append("sell_orders_exceed_visible_long_position")
        if len(group) > 1:
            # Could be OCO, brackets or duplicate exits. Cannot infer linkage from a flat list.
            blockers.append("multiple_active_orders_require_linkage_reconciliation")
    for symbol in position_by_symbol:
        if symbol not in active_by_symbol:
            blockers.append("option_position_exit_not_reconciled")
    blockers = sorted(set(blockers))
    return {"lifecycle_verified": not blockers, "blockers": blockers,
            "active_option_order_count": sum(len(g) for g in active_by_symbol.values()),
            "partially_filled_option_order_count": partial,
            "pending_cancel_replace_count": pending_transitions,
            "option_position_count": len(position_by_symbol),
            "orders_enabled": False, "execution_ready": False,
            "not_an_order_authorization": True}
