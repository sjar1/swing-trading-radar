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
    result = {"mode": "PAPER_READ_ONLY", "orders_submitted": 0,
              "orders_modified": 0, "positions": rows}
    print(json.dumps(result, indent=2))
    with open("paper-bracket-probe.json", "w", encoding="utf-8") as out:
        json.dump(result, out, indent=2)


if __name__ == "__main__":
    main()
