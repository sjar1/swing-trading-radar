"""Fail-closed, GET-only PAPER stop coverage and lifecycle diagnostics.

Only ticker, status, and categorical reasons are intended for summaries. Never
publish broker IDs, raw orders, credentials or precise account balances.
"""
from datetime import datetime, timezone
from decimal import Decimal
from short_hold_broker_history_reconciliation import ACTIVE, FINAL, dec, flatten


def _fresh(stamp, now, seconds=300):
    try:
        value = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        age = (now - value).total_seconds()
        return value.tzinfo is not None and 0 <= age <= seconds
    except (TypeError, ValueError, OverflowError):
        return False


def audit_positions(snapshot, *, now=None, max_age_seconds=300):
    """Read-only facts, never authorization to open, close or modify orders."""
    now = now or datetime.now(timezone.utc)
    if not isinstance(snapshot, dict):
        snapshot = {}
    positions = snapshot.get("positions")
    orders = snapshot.get("orders")
    valid_source = snapshot.get("environment") == "paper"
    fresh = _fresh(snapshot.get("generated_at"), now, max_age_seconds)
    valid_lists = isinstance(positions, list) and isinstance(orders, list)
    def malformed_tree(items):
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                return True
            legs = item.get("legs")
            if legs is not None and (not isinstance(legs, list) or malformed_tree(legs)):
                return True
        return False

    malformed_orders = isinstance(orders, list) and malformed_tree(orders)
    flat, conflicts = flatten(orders) if isinstance(orders, list) else ([], {"missing"})
    results = []
    for position in positions if isinstance(positions, list) else []:
        symbol = position.get("symbol") if isinstance(position, dict) else None
        qty = dec(position.get("qty")) if isinstance(position, dict) else None
        reasons = []
        if not valid_source:
            reasons.append("paper_environment_unverified")
        if not fresh:
            reasons.append("snapshot_stale_or_invalid")
        if not isinstance(symbol, str) or not symbol:
            reasons.append("position_identity_invalid")
        if qty is None or qty <= 0:
            reasons.append("position_quantity_invalid")
        if conflicts:
            reasons.append("conflicting_broker_orders")
        if malformed_orders:
            reasons.append("malformed_broker_order_tree")
        if not valid_lists:
            reasons.append("broker_snapshot_lists_invalid")
        related = [o for o in flat if o.get("symbol") == symbol and o.get("side") == "sell"]
        active_stops = [o for o in related if o.get("status") in ACTIVE and
                        o.get("type") in ("stop", "stop_limit")]
        if not active_stops:
            reasons.append("no_active_stop_visible")
        if len(active_stops) > 1:
            reasons.append("multiple_active_stops_ambiguous")
        valid_stop = None
        if len(active_stops) == 1:
            stop = active_stops[0]
            stop_price = dec(stop.get("stop_price"))
            ordered = dec(stop.get("qty"))
            filled = dec(stop.get("filled_qty"))
            if stop_price is None or stop_price <= 0:
                reasons.append("stop_price_invalid")
            if (ordered is None or filled is None or filled < 0 or ordered <= 0 or
                    filled > ordered or qty is None or ordered - filled != qty):
                reasons.append("stop_remaining_quantity_mismatch")
            if stop.get("time_in_force") != "gtc":
                reasons.append("stop_not_gtc")
            if stop.get("status") == "held":
                reasons.append("held_stop_activation_unverified")
            if not reasons:
                valid_stop = stop
        if any(o.get("type") == "limit" and o.get("status") in ACTIVE for o in related) and valid_stop is None:
            reasons.append("active_sell_limit_without_verified_stop")
        if any(o.get("type") in ("stop", "stop_limit") and o.get("status") in FINAL for o in related):
            reasons.append("historical_stop_terminal_state_review")
        if any(o.get("type") == "limit" and o.get("status") == "expired" for o in related):
            reasons.append("historical_target_expired")
        if snapshot.get("history_complete") is not True:
            reasons.append("order_history_not_certified_complete")
        # Historical uncertainty is distinct from the current observable GTC stop.
        covered = (valid_stop is not None and valid_source and fresh and
                   not conflicts and valid_lists and qty is not None and qty > 0)
        results.append({
            "ticker": symbol if isinstance(symbol, str) else None,
            "status": "VISIBLE_GTC_STOP_ADVISORY" if covered else "STOP_REVIEW_REQUIRED",
            "visible_active_gtc_stop": bool(covered),
            "protective_stop_verified": False,  # full brokerage reconciliation is required
            "reasons": sorted(set(reasons)),
            "action": "READ_ONLY_REVIEW",
        })
    status = "READ_ONLY_REVIEW_REQUIRED"
    return {
        "mode": "PAPER_READ_ONLY",
        "status": status,
        "snapshot_fresh": bool(fresh),
        "history_complete": snapshot.get("history_complete") is True,
        "protective_stop_verified": False,
        "positions_count": len(positions) if isinstance(positions, list) else 0,
        "orders_count": len(orders) if isinstance(orders, list) else 0,
        "visible_gtc_stop_count": sum(r["visible_active_gtc_stop"] for r in results),
        "stop_review_count": sum(not r["visible_active_gtc_stop"] for r in results),
        "positions": results,
        "orders_submitted": 0,
        "orders_cancelled": 0,
        "automatic_selling_enabled": False,
    }
