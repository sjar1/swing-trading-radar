"""Broker-linked split stop verification and read-only add-on sizing."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from swing_risk_limit import TRADE_RISK_FRACTION

ACTIVE = {"new", "accepted", "held", "partially_filled"}
FINAL = {"filled", "canceled", "expired", "rejected", "replaced"}
FIELDS = ("symbol", "side", "type", "status", "qty", "filled_qty",
          "time_in_force", "stop_price", "limit_price")


def remaining(order):
    total, filled = Decimal(order["qty"]), Decimal(order["filled_qty"])
    if not total.is_finite() or not filled.is_finite() or not 0 <= filled <= total:
        raise ValueError("Invalid order quantity")
    return total - filled


def verify_split_stops(position, open_orders, history, *, allow_single=False, include_exit_details=False):
    """Return stop blocks and an evidence status for multiple linked exits."""
    if len(open_orders) >= 500 or len(history) >= 500:
        return (), "inventory_incomplete"
    symbol = position["symbol"]
    evidence = {}
    opened = {}
    for roots in (open_orders, history):
        for root in roots:
            for item in (root, *(root.get("legs") or [])):
                if item.get("symbol") != symbol:
                    continue
                identifier = item.get("id")
                if not identifier:
                    return (), "missing_order_identity"
                fingerprint = tuple(item.get(field) for field in FIELDS)
                if evidence.setdefault(identifier, fingerprint) != fingerprint:
                    return (), "conflicting_duplicate_order"
                if roots is open_orders and item.get("status") not in FINAL:
                    opened[identifier] = item
    matches = {}
    try:
        quantity = Decimal(position["qty"])
        for root in (*open_orders, *history):
            legs = root.get("legs") or []
            if root.get("order_class") == "oco":
                pair = (root, *legs)
            elif (root.get("order_class") == "bracket" and root.get("side") == "buy"
                  and root.get("status") == "filled"):
                pair = legs
            else:
                continue
            if len(pair) != 2 or any(
                item.get("symbol") != symbol or item.get("side") != "sell"
                or item.get("status") not in ACTIVE or item.get("time_in_force") != "gtc"
                for item in pair
            ):
                continue
            targets = [item for item in pair if item.get("type") == "limit"]
            stops = [item for item in pair if item.get("type") in {"stop", "stop_limit"}]
            if len(targets) != 1 or len(stops) != 1:
                continue
            target, stop = targets[0], stops[0]
            if target["id"] not in opened:
                continue
            shares, price = remaining(stop), Decimal(stop["stop_price"])
            if not price.is_finite() or price <= 0 or shares <= 0 or shares != remaining(target):
                return (), "linked_stop_quantity_or_price_invalid"
            if stop["type"] == "stop_limit":
                floor = Decimal(stop["limit_price"])
                if not floor.is_finite() or not 0 < floor <= price:
                    return (), "linked_stop_limit_invalid"
                price = floor
            if include_exit_details:
                target_price = Decimal(target["limit_price"])
                if not target_price.is_finite() or target_price <= Decimal(stop["stop_price"]):
                    return (), "invalid_take_profit_price"
                if any(Decimal(order["filled_qty"]) or order["status"] == "partially_filled"
                       for order in (target, stop)):
                    return (), "exit_fill_requires_reconciliation"
                matches[(target["id"], stop["id"])] = (
                    shares, price, target_price, stop["type"], target["id"], stop["id"],
                )
            else:
                matches[(target["id"], stop["id"])] = (shares, price)
        if len(matches) < (1 if allow_single else 2):
            return (), "split_coverage_incomplete" if matches else "no_split_matches"
        ids = [identifier for pair in matches for identifier in pair]
        if len(ids) != len(set(ids)) or not opened.keys() <= set(ids):
            return (), "overlapping_or_competing_orders"
        if sum(block[0] for block in matches.values()) != quantity:
            return (), "split_quantity_mismatch"
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return (), "invalid_split_order_data"
    return tuple(matches.values()), "verified"


def block_risk(blocks, reference_price):
    reference = Decimal(str(reference_price))
    return sum((shares * max(Decimal(0), reference - stop) for shares, stop in blocks), Decimal(0))


def addon_quantity(blocks, equity, average_entry, entry_limit, stop, pending_risk,
                   portfolio_headroom, buying_power):
    """Return an indicative whole-share quantity; never call a broker."""
    if not blocks:
        return 0
    equity, entry_limit, stop, pending_risk, portfolio_headroom, buying_power = (
        Decimal(str(value)) for value in
        (equity, entry_limit, stop, pending_risk, portfolio_headroom, buying_power)
    )
    if not all(value.is_finite() for value in
               (equity, entry_limit, stop, pending_risk, portfolio_headroom, buying_power)):
        return 0
    if not 0 < stop < entry_limit or equity <= 0 or pending_risk != 0:
        return 0
    headroom = min(equity * TRADE_RISK_FRACTION - block_risk(blocks, average_entry), portfolio_headroom)
    allocation = min(buying_power, equity * Decimal("0.25"))
    if headroom <= 0 or allocation <= 0:
        return 0
    return int(min(headroom // (entry_limit - stop), allocation // entry_limit))


def weighted_exit_preview(position, open_orders, history):
    """Calculate a review-only quote for verified linked stop-market exits."""
    symbol = position["symbol"]
    if any(order.get("symbol") == symbol and order.get("side") == "buy"
           and order.get("status") not in FINAL for order in open_orders):
        return {"status": "pending_buy_requires_reconciliation"}
    blocks, status = verify_split_stops(position, open_orders, history, include_exit_details=True)
    if not blocks:
        return {"status": status}
    if any(block[3] != "stop" for block in blocks):
        return {"status": "stop_limit_requires_separate_review"}

    qty = sum(block[0] for block in blocks)
    stop = sum(block[0] * block[1] for block in blocks) / qty
    target = sum(block[0] * block[2] for block in blocks) / qty
    stop = stop.quantize(Decimal(".01") if stop >= 1 else Decimal(".0001"), rounding=ROUND_HALF_UP)
    target = target.quantize(Decimal(".01") if target >= 1 else Decimal(".0001"), rounding=ROUND_HALF_UP)
    try:
        mark = Decimal(position["current_price"])
        entry = Decimal(position["avg_entry_price"])
    except (KeyError, TypeError, InvalidOperation):
        return {"status": "position_prices_unavailable"}
    if not all(x.is_finite() and x > 0 for x in (mark, entry)):
        return {"status": "position_prices_invalid"}
    if not 0 < stop < mark < target:
        return {"status": "invalid_rounded_exit_prices"}
    reference = max(mark, entry)
    return {
        "status": "review_only",
        "quantity": qty,
        "stop": stop,
        "take_profit": target,
        "current_risk": block_risk(((block[0], block[1]) for block in blocks), reference),
        "proposed_risk": block_risk(((qty, stop),), reference),
        "lowers_existing_stop": any(stop < block[1] for block in blocks),
        "exit_order_ids": tuple((block[4], block[5]) for block in blocks),
    }
