"""Owner-approved one-share QBTS pilot. Manual GitHub dispatch only."""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from alpaca_paper import (
    BASE, MAX_TOTAL_OPEN_RISK, conservative_open_risk, request, trade_plan,
    verified_current_bracket_stops,
)
from swing_split_stop_ledger import addon_quantity, block_risk, verify_split_stops

CENTRAL = ZoneInfo("America/Chicago")
CLIENT_ID = "bot1-qbts-addon-paper-pilot-v1"
VERIFIED = {"broker_visible_full_quantity_stop", "broker_verified_linked_held_bracket_stop",
            "broker_verified_linked_oco_stop", "broker_verified_split_stops"}


def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def run(payload, expected_account, approval, broker=request, now=None):
    require(BASE == "https://paper-api.alpaca.markets" and expected_account,
            "Dedicated Bot 1 PAPER account binding required")
    now = now or datetime.now(timezone.utc)
    account = broker("GET", "/v2/account")
    require(account.get("id") == expected_account and account.get("status") == "ACTIVE"
            and account.get("trading_blocked") is False, "Bot 1 PAPER account unavailable")
    clock = broker("GET", "/v2/clock")
    require(clock.get("is_open") is True and
            abs(now - datetime.fromisoformat(clock["timestamp"])) <= timedelta(seconds=60),
            "Fresh regular-session broker clock required")
    session = now.astimezone(CENTRAL).date().isoformat()
    signal_age = now - datetime.fromisoformat(payload["generated_at"])
    require(timedelta(0) <= signal_age <= timedelta(minutes=15), "Fresh intraday signal required")
    signals = [item for item in payload.get("signals", []) if item.get("ticker") == "QBTS"
               and item.get("date") == session and item.get("qualified") is True
               and item.get("strategy") in {"momentum", "momentum_pullback"}]
    require(len(signals) == 1, "Exactly one qualified QBTS signal is required")

    positions = broker("GET", "/v2/positions")
    orders = broker("GET", "/v2/orders?status=open&limit=500&nested=true")
    history = broker("GET", "/v2/orders?status=all&limit=500&nested=true&direction=desc")
    require(len(orders) < 500 and len(history) < 500, "Broker order inventory incomplete")
    buys = [item for root in orders for item in (root, *(root.get("legs") or []))
            if item.get("side") == "buy"]
    require(not buys, "Pending buys must settle before the pilot")
    matches = [item for item in positions if item.get("symbol") == "QBTS"
               and item.get("asset_class") == "us_equity" and item.get("side") == "long"]
    require(len(matches) == 1, "Existing long QBTS position required")
    position = matches[0]
    blocks, _ = verify_split_stops(position, orders, history)
    require(blocks, "QBTS split stops are not fully verified")
    equity, buying_power = Decimal(account["equity"]), Decimal(account["buying_power"])
    bracket_stops = verified_current_bracket_stops(positions, orders, history)
    ledger = conservative_open_risk(positions, orders, float(equity), bracket_stops, history)
    require(all(item["source"] in VERIFIED for item in ledger["positions"]),
            "Portfolio stop coverage requires reconciliation")
    plan = trade_plan(signals[0], float(equity), float(buying_power))
    require(plan, "No valid one-share bracket plan")
    headroom = equity * Decimal(str(MAX_TOTAL_OPEN_RISK)) - Decimal(str(ledger["total"]))
    shares = addon_quantity(blocks, equity, position["avg_entry_price"], plan["limit"],
                            plan["stop"], 0, headroom, buying_power)
    require(shares >= 1, "Zero eligible QBTS add-on shares")
    require(Decimal(position["qty"]) * Decimal(str(plan["limit"])) + Decimal(str(plan["limit"]))
            <= equity * Decimal("0.25"), "Combined QBTS allocation would exceed 25%")
    limit, stop, target = (f"{plan[key]:.2f}" for key in ("limit", "stop", "target"))
    exact = f"APPROVE BOT1 PAPER QBTS 1 {session} {limit} {stop} {target}"
    if not approval:
        return {"status": "review_only", "symbol": "QBTS", "shares": 1, "limit": limit,
                "stop": stop, "target": target,
                "planned_risk": str(Decimal(limit) - Decimal(stop)),
                "combined_ticker_risk": str(block_risk(blocks, position["avg_entry_price"])
                                            + Decimal(limit) - Decimal(stop)),
                "approval": exact}
    require(approval == exact, "Owner approval does not match the current one-share bracket")

    lookup = "/v2/orders:by_client_order_id?client_order_id=" + CLIENT_ID
    try:
        broker("GET", lookup)
    except RuntimeError as exc:
        if str(exc) != "Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404":
            raise
    else:
        raise RuntimeError("The one-time QBTS pilot already has a broker order")
    fresh = broker("GET", "/v2/positions/QBTS")
    require(all(fresh.get(key) == position.get(key) for key in ("qty", "side", "avg_entry_price")),
            "QBTS position changed during preparation")
    require(broker("GET", "/v2/orders?status=open&limit=500&nested=true") == orders,
            "Open orders changed during preparation")
    require(broker("GET", "/v2/clock").get("is_open") is True, "Regular session closed")
    order = {"symbol": "QBTS", "qty": "1", "side": "buy", "type": "limit", "time_in_force": "gtc",
             "limit_price": limit, "order_class": "bracket", "stop_loss": {"stop_price": stop},
             "take_profit": {"limit_price": target}, "client_order_id": CLIENT_ID}
    try:
        result = broker("POST", "/v2/orders", order)
    except (OSError, RuntimeError):
        raise RuntimeError("Broker submission outcome uncertain. Reconcile the pilot ID before retrying.") from None
    require(result.get("client_order_id") == CLIENT_ID, "Broker acknowledgment requires reconciliation")
    return {"status": "broker_acknowledged", "broker_status": result.get("status"), "shares": 1}


if __name__ == "__main__":
    owner = os.environ.get("REPO_OWNER")
    require(owner and os.environ.get("GITHUB_ACTOR") == owner
            and os.environ.get("TRIGGERING_ACTOR") == owner
            and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
            and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1", "Fresh owner dispatch on main required")
    payload = json.loads(Path("docs/data/intraday_signals.json").read_text())
    print(json.dumps(run(payload, os.environ.get("BOT1_PAPER_EXPECTED_ACCOUNT_ID"),
                         os.environ.get("QBTS_PILOT_APPROVAL", ""))))
