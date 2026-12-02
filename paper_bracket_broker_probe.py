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
              "orders_modified": 0, "positions": rows, "order_shapes": shapes}
    print(json.dumps(result, indent=2))
    with open("paper-bracket-probe.json", "w", encoding="utf-8") as out:
        json.dump(result, out, indent=2)


if __name__ == "__main__":
    main()
