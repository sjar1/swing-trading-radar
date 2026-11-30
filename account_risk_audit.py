"""Independent, read-only reconciliation of Swing and Intraday Alpaca PAPER accounts."""
import json, math, os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

BASE = "https://paper-api.alpaca.markets"
OUT = Path("docs/data/account_risk_audit.json")

def fetch(path, key, secret):
    if not path.startswith("/v2/") or "://" in path:
        raise ValueError("Invalid path")
    req = Request(BASE + path, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}, method="GET")
    with urlopen(req, timeout=20) as response:
        return json.loads(response.read())

def audit():
    output = {"generated_at": datetime.now(timezone.utc).isoformat(),
              "mode": "PAPER_READ_ONLY", "orders_submitted": 0, "orders_modified": 0}
    required = ["ALPACA_API_KEY", "ALPACA_API_SECRET",
                "ALPACA_INTRADAY_API_KEY", "ALPACA_INTRADAY_API_SECRET"]
    if not all(os.getenv(k) for k in required):
        return {**output, "status": "missing_credentials", "account_relationship": "unverified"}
    try:
        swing_key, swing_secret = (os.environ[k] for k in required[:2])
        intra_key, intra_secret = (os.environ[k] for k in required[2:])
        a = fetch("/v2/account", swing_key, swing_secret)
        b = fetch("/v2/account", intra_key, intra_secret)
        if not a.get("id") or not b.get("id"):
            return {**output, "status": "account_identity_missing", "account_relationship": "unverified"}
        shared = a["id"] == b["id"]
        positions = fetch("/v2/positions", swing_key, swing_secret)
        orders = fetch("/v2/orders?status=open&limit=500&nested=true", swing_key, swing_secret)
        if not isinstance(positions, list) or not isinstance(orders, list) or len(orders) >= 500:
            return {**output, "status": "incomplete_broker_data", "account_relationship": "shared" if shared else "separate"}
        equity = float(a["equity"])
        if not math.isfinite(equity) or equity <= 0:
            return {**output, "status": "invalid_equity"}
        exposure = sum(abs(float(p["market_value"])) for p in positions)
        pending_buys = [o for o in orders if o.get("side") == "buy"]
        owned_intraday = [o for o in orders if str(o.get("client_order_id", "")).startswith("intraday-")]
        unprotected = []
        for p in positions:
            symbol = p["symbol"]
            related = [o for parent in orders for o in [parent, *(parent.get("legs") or [])]
                       if o.get("symbol") == symbol and o.get("side") == "sell"]
            if not any(o.get("stop_price") is not None or o.get("type") in ("stop", "stop_limit", "trailing_stop") for o in related):
                unprotected.append(symbol)
        plans = []
        for p in positions:
            if p["symbol"] not in ("GRAB", "LYFT", "RIOT"):
                continue
            qty = float(p["qty"])
            entry = float(p["avg_entry_price"])
            budget = equity * 0.01
            # Reference proposals from the latest published ATR report are advisory only.
            plans.append({"ticker": p["symbol"], "shares": qty, "entry": round(entry, 4),
                          "risk_budget_dollars": round(budget, 2),
                          "status": "reference_stop_and_broker_quote_require_revalidation",
                          "order_submitted": False, "action": "manual_review_only"})
        return {**output, "status": "verified_read_only",
                "legacy_protection_plans": plans,
                "account_relationship": "shared" if shared else "separate",
                "swing_account_status": a.get("status"), "intraday_account_status": b.get("status"),
                "equity": round(equity, 2), "gross_position_market_value": round(exposure, 2),
                "position_count": len(positions), "pending_buy_order_count": len(pending_buys),
                "open_order_count": len(orders), "intraday_tagged_open_orders": len(owned_intraday),
                "unprotected_symbols": unprotected,
                "swing_max_positions": 10, "intraday_reserved_slots_configured": 2,
                "conservative_available_slots": max(0, 4-len(positions)-len(pending_buys)),
                "risk_budget_per_position": round(equity*0.01, 2),
                "risk_exposure_verified": False,
                "risk_note": "Actual portfolio downside cannot be established from position values without verified stop and ownership data. No risk limits changed."}
    except (HTTPError, URLError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return {**output, "status": "broker_audit_unavailable", "failure_type": type(exc).__name__,
                "account_relationship": "unverified"}

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    result = audit()
    OUT.write_text(json.dumps(result, indent=2) + "\n")
    print("Read-only PAPER account audit:", result["status"], result.get("account_relationship"))
