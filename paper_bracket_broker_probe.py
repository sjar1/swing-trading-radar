"""Read-only Alpaca PAPER bracket evidence probe; prints no account/order identifiers."""
import json
from alpaca_paper import request, bracket_stop_relationship_audit, conservative_open_risk


def main():
    positions = request("GET", "/v2/positions")
    orders = request("GET", "/v2/orders?status=open&limit=500&nested=true")
    relationships = bracket_stop_relationship_audit(positions, orders)
    risk = conservative_open_risk(positions, orders, 10000.0)
    sources = {x["ticker"]: x["source"] for x in risk["positions"]}
    rows = []
    for row in relationships:
        symbol = row["ticker"]
        rows.append({
            "ticker": symbol,
            "linked_held_bracket_stop_verified": row["held_bracket_stop_verified"],
            "relationship_status": row["status"],
            "full_quantity_stop_source": sources.get(symbol, "missing"),
        })
    # Order history can include held bracket exits omitted by status=open.
    # Report only shapes, not broker IDs, prices, or quantities.
    history = request("GET", "/v2/orders?status=all&limit=500&nested=true&direction=desc")
    symbols = {p.get("symbol") for p in positions}
    historical_shapes = []
    for order in history:
        if order.get("symbol") not in symbols:
            continue
        historical_shapes.append({
            "ticker": order.get("symbol"),
            "side": order.get("side"),
            "type": order.get("type"),
            "status": order.get("status"),
            "order_class": order.get("order_class"),
            "has_parent_reference": bool(order.get("parent_order_id")),
            "nested_leg_count": len(order.get("legs") or []),
            "nested_legs": [
                {"side": leg.get("side"), "type": leg.get("type"),
                 "status": leg.get("status"),
                 "has_parent_reference": bool(leg.get("parent_order_id"))}
                for leg in (order.get("legs") or [])
            ],
        })
    # Match current bracket history to broker-visible active take-profit IDs.
    # Alpaca's nested bracket legs do not expose parent_order_id.
    current_exit_ids = {str(o.get("id")) for o in orders if o.get("side") == "sell"
                        and o.get("type") == "limit" and o.get("status") in ("new", "accepted")}
    verified_brackets = []
    for position in positions:
        symbol = position.get("symbol")
        matches = []
        try:
            position_qty = float(position["qty"])
        except (ValueError, KeyError, TypeError):
            position_qty = 0
        for parent in history:
            if (parent.get("symbol") != symbol or parent.get("side") != "buy" or
                    parent.get("status") != "filled" or parent.get("order_class") != "bracket"):
                continue
            legs = parent.get("legs") or []
            active_limits = [leg for leg in legs if leg.get("side") == "sell" and
                             leg.get("type") == "limit" and leg.get("status") in ("new", "accepted")
                             and str(leg.get("id")) in current_exit_ids]
            held_stops = [leg for leg in legs if leg.get("side") == "sell" and
                          leg.get("type") in ("stop", "stop_limit") and leg.get("status") == "held"
                          and leg.get("stop_price") is not None]
            if len(legs) != 2 or len(active_limits) != 1 or len(held_stops) != 1:
                continue
            try:
                valid_qty = (position_qty > 0 and
                             float(active_limits[0]["qty"]) == position_qty and
                             float(held_stops[0]["qty"]) == position_qty)
                valid_stop = float(held_stops[0]["stop_price"]) > 0
            except (ValueError, KeyError, TypeError):
                continue
            if valid_qty and valid_stop:
                matches.append(parent)
        verified_brackets.append({
            "ticker": symbol,
            "current_bracket_verified": len(matches) == 1,
            "matching_current_brackets": len(matches),
            "held_stop_broker_status": "held" if len(matches) == 1 else "unverified",
            "execution_gate_changed": False,
        })
    # Diagnostic metadata only: no IDs, prices, or quantities published.
    shapes = []
    for order in orders:
        if order.get("symbol") not in {p.get("symbol") for p in positions}:
            continue
        legs = order.get("legs") or []
        shapes.append({
            "ticker": order.get("symbol"),
            "parent_side": order.get("side"),
            "parent_type": order.get("type"),
            "parent_status": order.get("status"),
            "parent_order_class": order.get("order_class"),
            "nested_leg_count": len(legs),
            "nested_legs": [
                {"side": leg.get("side"), "type": leg.get("type"),
                 "status": leg.get("status"),
                 "has_parent_reference": bool(leg.get("parent_order_id")),
                 "has_stop_price": leg.get("stop_price") is not None}
                for leg in legs
            ],
        })
    result = {"mode": "PAPER_READ_ONLY", "orders_submitted": 0,
              "orders_modified": 0, "positions": rows, "order_shapes": shapes, "historical_order_shapes": historical_shapes[:50], "current_bracket_matches": verified_brackets}
    print(json.dumps(result, indent=2))
    with open("paper-bracket-probe.json", "w", encoding="utf-8") as out:
        json.dump(result, out, indent=2)


if __name__ == "__main__":
    main()
