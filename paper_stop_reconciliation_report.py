"""Read-only, aggregate PAPER protective-order audit; no broker writes."""
import json
from pathlib import Path


def audit(snapshot):
    rows = []
    positions = snapshot.get("positions", [])
    lifecycle = {x["ticker"]: x for x in snapshot.get("position_lifecycle_audit", [])}
    ledger = {x["ticker"]: x for x in snapshot.get("execution_diagnostics", {}).get("open_risk_ledger", {}).get("positions", [])}
    for position in positions:
        symbol = position["ticker"]
        finding = lifecycle.get(symbol, {})
        risk = ledger.get(symbol, {})
        verified = risk.get("source") == "broker_visible_full_quantity_stop"
        rows.append({
            "ticker": symbol,
            "shares": position["shares"],
            "sell_orders_visible": finding.get("open_sell_orders"),
            "protective_stop_visible": finding.get("protective_sell_order_visible", False),
            "full_quantity_stop_verified": verified,
            "status": "VERIFIED_VISIBLE" if verified else "BROKER_ORDER_REVIEW_REQUIRED",
            "reason": risk.get("source", "missing_broker_evidence"),
        })
    return {"generated_at": snapshot.get("generated_at"), "mode": "READ_ONLY",
            "broker_orders_modified": False, "broker_orders_submitted": False,
            "positions": rows, "unverified_count": sum(not x["full_quantity_stop_verified"] for x in rows)}


def main():
    snapshot = json.loads(Path("docs/data/alpaca_paper.json").read_text(encoding="utf-8"))
    result = audit(snapshot)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
