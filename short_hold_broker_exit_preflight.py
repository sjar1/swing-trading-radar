"""Fail-closed, read-only PAPER short-hold broker exit preflight.

No API requests, order cancellation or order submission. This examines a supplied
fresh broker snapshot; it never authorizes an exit.
"""
from datetime import datetime, timezone


def preflight(position, open_orders, entry_metadata, now=None):
    now = now or datetime.now(timezone.utc)
    symbol = position.get("symbol")
    reasons = []
    try:
        qty = float(position["qty"])
        if not symbol or qty <= 0 or not qty.is_integer():
            reasons.append("invalid_position_quantity")
    except (ValueError, TypeError, KeyError):
        qty = None
        reasons.append("invalid_position_quantity")
    metadata = (entry_metadata or {}).get(symbol) or {}
    if metadata.get("status") != "filled" or not metadata.get("entry_filled_at"):
        reasons.append("unconfirmed_or_partial_entry_fill")
    relevant = []
    for order in open_orders or []:
        if order.get("symbol") == symbol:
            relevant.append(order)
        for leg in order.get("legs") or []:
            if leg.get("symbol") == symbol:
                relevant.append(leg)
    sells = [o for o in relevant if o.get("side") == "sell" and o.get("status") not in
             ("filled", "canceled", "expired", "rejected", "replaced")]
    if not sells:
        reasons.append("no_active_exit_orders")
    if qty is not None:
        for o in sells:
            try:
                ordered = float(o["qty"])
                filled = float(o.get("filled_qty") or 0)
                if ordered <= 0 or filled < 0 or filled > ordered or ordered - filled != qty:
                    reasons.append("exit_quantity_or_partial_fill_mismatch")
            except (ValueError, TypeError, KeyError):
                reasons.append("exit_quantity_or_partial_fill_mismatch")
    stops = [o for o in sells if o.get("type") in ("stop", "stop_limit")]
    targets = [o for o in sells if o.get("type") == "limit"]
    if len(stops) != 1 or len(targets) != 1:
        reasons.append("bracket_exit_pair_not_uniquely_visible")
    if len(stops) == 1 and len(targets) == 1:
        parent_stop = stops[0].get("parent_order_id")
        parent_target = targets[0].get("parent_order_id")
        if not parent_stop or parent_stop != parent_target:
            reasons.append("bracket_relationship_not_broker_verified")
    if len({o.get("id") for o in sells}) != len(sells) or any(not o.get("id") for o in sells):
        reasons.append("exit_order_identity_ambiguous")
    # A complete broker snapshot and verified bracket relationship are required.
    # Even if the checks pass, any future execution requires separate authorization.
    return {"ticker": symbol, "mode": "PAPER_READ_ONLY",
            "preflight_passed": not reasons, "reasons": sorted(set(reasons)),
            "action": "REVIEW_ONLY", "orders_submitted": 0,
            "orders_cancelled": 0, "automatic_exit_enabled": False,
            "requires_fresh_broker_snapshot": True,
            "requires_separate_execution_authorization": True}
