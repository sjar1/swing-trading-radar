"""Read-only reconciliation of Alpaca PAPER positions and broker order history.

This module never connects to a broker or sends/cancels/replaces orders.
Snapshots must be collected independently from the PAPER endpoint.
"""
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
import json
import sys

ACTIVE = {"new", "accepted", "pending_new", "partially_filled", "held", "accepted_for_bidding"}
FINAL = {"filled", "canceled", "expired", "rejected", "replaced", "done_for_day"}

def dec(value):
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None

def flatten(orders):
    """Deduplicate nested legs and top-level orders by broker ID; reject conflicting copies."""
    seen, conflicts = {}, set()
    def visit(o, parent=None):
        if not isinstance(o, dict):
            return
        item = dict(o)
        if parent and not item.get("parent_order_id"):
            item["parent_order_id"] = parent
        oid = item.get("id")
        if oid:
            if oid in seen:
                fields = ("symbol", "side", "type", "status", "qty", "filled_qty", "parent_order_id", "filled_avg_price", "stop_price", "limit_price", "time_in_force", "order_class")
                if any(str(seen[oid].get(k)) != str(item.get(k)) for k in fields
                       if seen[oid].get(k) is not None and item.get(k) is not None):
                    conflicts.add(oid)
                # Prefer record with explicit linkage and richer fields.
                if len([v for v in item.values() if v is not None]) > len([v for v in seen[oid].values() if v is not None]):
                    seen[oid] = item
            else:
                seen[oid] = item
        for leg in (o.get("legs") if isinstance(o.get("legs"), list) else []):
            visit(leg, oid)
    for order in orders or []:
        visit(order)
    return list(seen.values()), conflicts

def reconcile(position, orders, entry_metadata, *, snapshot_at=None, now=None, max_age_seconds=300):
    """Return advisory-only findings; fail closed on incomplete or stale history."""
    now = now or datetime.now(timezone.utc)
    reasons = []
    if not isinstance(position, dict):
        position = {}
        reasons.append("invalid_position_record")
    symbol = position.get("symbol") or position.get("ticker")
    qty = dec(position.get("qty", position.get("shares")))
    if not symbol or qty is None or qty <= 0:
        reasons.append("invalid_position")
    if not snapshot_at:
        reasons.append("snapshot_timestamp_missing")
    else:
        try:
            stamp = datetime.fromisoformat(str(snapshot_at).replace("Z", "+00:00"))
            if stamp.tzinfo is None or now.tzinfo is None or not (0 <= (now-stamp).total_seconds() <= max_age_seconds):
                reasons.append("snapshot_stale_or_invalid")
        except (ValueError, TypeError, OverflowError):
            reasons.append("snapshot_stale_or_invalid")
    meta = (entry_metadata if isinstance(entry_metadata, dict) else {}).get(symbol) or {}
    if not isinstance(meta, dict):
        reasons.append("entry_metadata_invalid")
        meta = {}
    entry_id = meta.get("entry_order_id") or meta.get("id")
    if meta.get("status") != "filled" or not meta.get("entry_filled_at") or not entry_id:
        reasons.append("entry_fill_history_unverified")
    if meta.get("entry_filled_at"):
        try:
            entry_stamp = datetime.fromisoformat(str(meta["entry_filled_at"]).replace("Z", "+00:00"))
            if entry_stamp.tzinfo is None or entry_stamp > now:
                reasons.append("entry_fill_timestamp_invalid")
            elif snapshot_at:
                snapshot_stamp = datetime.fromisoformat(str(snapshot_at).replace("Z", "+00:00"))
                if snapshot_stamp.tzinfo is None or entry_stamp > snapshot_stamp:
                    reasons.append("entry_fill_timestamp_invalid")
        except (ValueError, TypeError, OverflowError):
            reasons.append("entry_fill_timestamp_invalid")
    if orders is None or not isinstance(orders, list) or not orders:
        reasons.append("broker_order_history_missing")
    if not isinstance(entry_metadata, dict):
        reasons.append("entry_metadata_invalid")
    def malformed_tree(items):
        for item in items:
            if not isinstance(item, dict) or not item.get("id"):
                return True
            legs = item.get("legs")
            if legs is not None and (not isinstance(legs, list) or malformed_tree(legs)):
                return True
        return False
    if isinstance(orders, list) and malformed_tree(orders):
        reasons.append("malformed_nested_order_history")
    rows, conflicts = flatten(orders if isinstance(orders, list) else [])
    if conflicts:
        reasons.append("conflicting_order_history")
    if any(not isinstance(o, dict) or not o.get("id") for o in (orders if isinstance(orders, list) else [])):
        reasons.append("order_identity_missing")
    entries = [o for o in rows if o.get("id") == entry_id] if entry_id else []
    if len(entries) != 1 or entries[0].get("side") != "buy" or entries[0].get("status") != "filled" or entries[0].get("symbol") != symbol:
        reasons.append("entry_order_not_broker_verified")
    else:
        filled = dec(entries[0].get("filled_qty"))
        ordered = dec(entries[0].get("qty"))
        if (filled is None or filled <= 0 or ordered is None or ordered <= 0
                or filled > ordered):
            reasons.append("entry_filled_quantity_unverified")
    if any(o.get("id") == entry_id and o.get("symbol") != symbol for o in rows):
        reasons.append("entry_symbol_mismatch")
    # Pending add-on buys can change the position after this snapshot, leaving
    # currently matched exits undersized. Never certify coverage while pending.
    if any(o.get("symbol") == symbol and o.get("side") == "buy"
           and o.get("status") in ACTIVE for o in rows):
        reasons.append("pending_entry_changes_position_exposure")
    exits = [o for o in rows if o.get("symbol") == symbol and o.get("side") == "sell"]
    if any(o.get("symbol") == symbol and o.get("side") not in ("buy", "sell") for o in rows):
        reasons.append("unknown_order_side")
    if any(o.get("side") == "sell" and not o.get("symbol") for o in rows):
        reasons.append("unattributed_exit_order")
    # An active buy without a symbol could belong to this position and increase
    # exposure beyond the currently sized exits. Treat it as ambiguous.
    if any(o.get("side") == "buy" and not o.get("symbol")
           and o.get("status") in ACTIVE for o in rows):
        reasons.append("unattributed_active_entry_order")
    # Unknown-side active orders without a ticker may be an unrecognized buy
    # that increases exposure, or a competing exit. Do not certify coverage.
    if any(not o.get("symbol") and o.get("side") not in ("buy", "sell")
           and o.get("status") in ACTIVE for o in rows):
        reasons.append("unattributed_active_unknown_side_order")
    if any(o.get("status") not in ACTIVE | FINAL for o in exits):
        reasons.append("unknown_exit_status")
    if any(o.get("status") == "partially_filled" or ((dec(o.get("filled_qty")) or 0) > 0
           and o.get("status") != "filled") for o in exits):
        reasons.append("partial_exit_fill_requires_review")
    executed = sum((dec(o.get("filled_qty")) or Decimal(0)) for o in exits
                   if (dec(o.get("filled_qty")) or 0) > 0)
    if executed > 0:
        reasons.append("historical_exit_fills_require_position_reconciliation")
    if any(o.get("status") in ACTIVE and (dec(o.get("filled_qty")) or 0) > 0 for o in exits):
        reasons.append("active_partial_fill_requires_review")
    if any((dec(o.get("filled_qty")) is None or dec(o.get("filled_qty")) < 0 or
            dec(o.get("qty")) is None or dec(o.get("qty")) <= 0 or
            dec(o.get("filled_qty")) > dec(o.get("qty")))
           for o in exits):
        reasons.append("invalid_exit_fill_quantities")
    if qty is not None and entries:
        entry_filled = dec(entries[0].get("filled_qty"))
        if entry_filled is None or entry_filled - executed != qty:
            reasons.append("entry_exit_position_ledger_mismatch")
    active = [o for o in exits if o.get("status") in ACTIVE]
    stops = [o for o in active if o.get("type") in ("stop", "stop_limit")]
    targets = [o for o in active if o.get("type") == "limit"]
    if len(stops) != 1 or len(targets) != 1 or len(active) != 2:
        reasons.append("active_bracket_pair_not_unique")
    if len(stops) == 1 and len(targets) == 1:
        a, b = stops[0], targets[0]
        if not a.get("parent_order_id") or a.get("parent_order_id") != b.get("parent_order_id") or a.get("parent_order_id") != entry_id:
            reasons.append("bracket_linkage_unverified")
        for order in (a, b):
            if order.get("time_in_force") != "gtc":
                reasons.append("overnight_exit_time_in_force_unverified")
            ordered, filled = dec(order.get("qty")), dec(order.get("filled_qty"))
            if ordered is None or filled is None or qty is None or ordered <= 0 or filled < 0 or filled > ordered or ordered-filled != qty:
                reasons.append("remaining_exit_quantity_mismatch")
        stop_price = dec(a.get("stop_price"))
        limit_price = dec(b.get("limit_price"))
        if stop_price is None or stop_price <= 0:
            reasons.append("protective_stop_price_unverified")
        if a.get("type") == "stop_limit":
            stop_limit_price = dec(a.get("limit_price"))
            if stop_limit_price is None or stop_limit_price <= 0 or (stop_price is not None and stop_limit_price > stop_price):
                reasons.append("protective_stop_limit_price_unverified")
        if limit_price is None or limit_price <= 0:
            reasons.append("profit_target_price_unverified")
        entry_price = dec(entries[0].get("filled_avg_price")) if entries else None
        if entry_price is None or entry_price <= 0:
            reasons.append("entry_fill_price_unverified")
        elif stop_price is not None and limit_price is not None:
            risk = entry_price - stop_price
            reward = limit_price - entry_price
            if risk <= 0 or reward <= 0 or abs(reward - 2 * risk) > Decimal("0.02"):
                reasons.append("two_to_one_target_unverified")
        if a.get("status") not in ACTIVE:
            reasons.append("protective_stop_inactive")
    return {
        "ticker": symbol, "mode": "PAPER_READ_ONLY", "reconciled": not reasons,
        "reasons": sorted(set(reasons)), "active_exit_ids": [o.get("id") for o in active],
        "historical_exit_filled_qty": str(executed),
        "protective_stop_verified": not reasons and len(stops) == 1,
        "action": "REVIEW_ONLY", "orders_submitted": 0, "orders_cancelled": 0,
        "automatic_time_based_selling_enabled": False,
        "requires_separate_execution_authorization": True,
    }

def main():
    """Offline JSON input only. No broker credentials or network requests."""
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python short_hold_broker_history_reconciliation.py snapshot.json")
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise SystemExit("PAPER snapshot must be a JSON object")
    if data.get("environment") != "paper" or not data.get("history_complete"):
        raise SystemExit("PAPER environment and complete broker history required")
    if not isinstance(data.get("positions"), list) or not data["positions"] or not isinstance(data.get("orders"), list) or not data["orders"] or not isinstance(data.get("entry_metadata"), dict):
        raise SystemExit("Nonempty PAPER positions, broker orders and entry metadata required")
    if any(not isinstance(p, dict) for p in data["positions"]):
        raise SystemExit("Malformed PAPER position record")
    result = [reconcile(p, data.get("orders"), data.get("entry_metadata"),
                        snapshot_at=data.get("generated_at")) for p in data.get("positions", [])]
    print(json.dumps({"mode": "PAPER_READ_ONLY", "results": result,
                      "orders_submitted": 0, "automatic_time_based_selling_enabled": False}, indent=2))

if __name__ == "__main__":
    main()
