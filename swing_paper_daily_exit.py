"""Attempt one lowest-P&L equity exit per session on Alpaca PAPER."""
import os
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote
from zoneinfo import ZoneInfo

from alpaca_paper import BASE, request

CENTRAL = ZoneInfo("America/Chicago")
WORKING = {"new", "accepted", "held", "partially_filled"}


def decimal(value):
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Nonfinite broker number")
    return result


def remaining(order):
    return decimal(order["qty"]) - decimal(order["filled_qty"])


def matching_exit_pair(orders, symbol, qty):
    if len(orders) != 1:
        return None
    root = orders[0]
    legs = root.get("legs") or []
    if root.get("order_class") == "oco":
        exits = [root, *legs]
    elif (root.get("order_class") == "bracket" and root.get("side") == "buy"
          and root.get("status") == "filled"):
        exits = legs
    else:
        return None
    if len(exits) != 2 or any(
        order.get("symbol") != symbol or order.get("side") != "sell"
        or order.get("status") not in WORKING or order.get("time_in_force") != "gtc"
        or not order.get("id") or remaining(order) != qty
        for order in exits
    ):
        return None
    targets = [order for order in exits if order["type"] == "limit"]
    stops = [order for order in exits if order["type"] in {"stop", "stop_limit"}]
    if len(targets) == len(stops) == 1 and targets[0]["id"] != stops[0]["id"]:
        return targets[0], stops[0]
    return None


def run(now, execute, expected_account, broker=request, current_time=None):
    local = now.astimezone(CENTRAL)
    session = local.date().isoformat()
    if execute and (local.weekday() >= 5 or local.hour != 14 or not 45 <= local.minute < 50):
        return "Outside the 2:45–2:49 p.m. Central execution window"
    if BASE != "https://paper-api.alpaca.markets" or not expected_account:
        raise RuntimeError("Bot 1 PAPER account binding is required")
    if broker("GET", "/v2/account").get("id") != expected_account:
        raise RuntimeError("Bot 1 PAPER account binding mismatch")
    clock = broker("GET", "/v2/clock")
    if execute and (clock.get("is_open") is not True or
                    datetime.fromisoformat(clock["timestamp"]).astimezone(CENTRAL).date() != local.date()):
        return "Regular trading session is closed"

    client_id = f"bot1-daily-exit-{session}"
    try:
        broker("GET", f"/v2/orders:by_client_order_id?client_order_id={client_id}")
    except RuntimeError as exc:
        if str(exc) != "Alpaca paper API GET /v2/orders:by_client_order_id returned HTTP 404":
            raise
    else:
        return "A daily exit order already exists for this session"

    positions = [
        item for item in broker("GET", "/v2/positions")
        if item.get("asset_class") == "us_equity" and item.get("side") == "long"
    ]
    if not positions:
        return "No long PAPER equity positions"
    position = min(positions, key=lambda item: (decimal(item["unrealized_pl"]), item["symbol"]))
    symbol, qty = position["symbol"], decimal(position["qty"])
    profit = decimal(position["unrealized_pl"])
    if profit >= 0:
        return "No negative unrealized P&L; no PAPER exit proposed"
    if qty <= 0 or qty != qty.to_integral_value():
        return f"{symbol}: unsupported share quantity"
    orders = broker("GET", f"/v2/orders?status=open&nested=true&limit=500&symbols={quote(symbol, safe='')}")
    if len(orders) >= 500:
        raise RuntimeError("Broker order list may be incomplete")
    pair = matching_exit_pair(orders, symbol, qty)
    if orders and not pair and all(
        order.get("side") == "sell" and not order.get("legs") and order.get("id")
        for order in orders
    ):
        # Filled entry parents may only appear in order history.
        history = broker("GET", f"/v2/orders?status=all&nested=true&limit=500&symbols={quote(symbol, safe='')}")
        open_ids = {order["id"] for order in orders}
        matches = []
        for parent in history:
            if parent.get("order_class") != "bracket":
                continue
            candidate = matching_exit_pair([parent], symbol, qty)
            if candidate:
                target, stop = candidate
                if target["id"] in open_ids and open_ids <= {target["id"], stop["id"]}:
                    matches.append(candidate)
        if len(matches) == 1:
            pair = matches[0]
    if not orders and decimal(position["qty_available"]) == qty:
        method, path = "POST", "/v2/orders"
        payload = {"symbol": symbol, "qty": str(int(qty)), "side": "sell",
                   "type": "market", "time_in_force": "day"}
    elif pair:
        target, stop = pair
        price = decimal(position["current_price"])
        discounted = price * Decimal("0.995")
        limit = discounted.quantize(Decimal("0.01") if discounted >= 1 else Decimal("0.0001"))
        if not decimal(stop["stop_price"]) < limit < decimal(target["limit_price"]):
            return f"{symbol}: sell limit cannot be lowered safely above the protective stop"
        method, path = "PATCH", f"/v2/orders/{quote(target['id'], safe='')}"
        payload = {"limit_price": str(limit)}
    else:
        return f"{symbol}: existing order coverage blocks a safe exit"

    if not execute:
        return f"Preview: {symbol}, {qty} shares, unrealized P&L ${profit}, {method}"
    if current_time:
        final_time = current_time().astimezone(CENTRAL)
        if final_time.date() != local.date() or final_time.hour != 14 or not 45 <= final_time.minute < 50:
            return "Execution window elapsed during broker checks"
    fresh = broker("GET", f"/v2/positions/{quote(symbol, safe='')}")
    if fresh.get("side") != "long" or decimal(fresh["qty"]) != qty:
        raise RuntimeError("Position changed during exit preparation")
    if decimal(fresh["unrealized_pl"]) >= 0:
        return f"{symbol}: unrealized P&L is no longer negative; no PAPER exit submitted"
    if method == "POST" and decimal(fresh["qty_available"]) != qty:
        raise RuntimeError("Position shares were reserved during exit preparation")
    payload["client_order_id"] = client_id
    try:
        order = broker(method, path, payload)
    except (RuntimeError, OSError):
        raise RuntimeError("Daily exit outcome uncertain. Reconcile the session order before retrying.") from None
    if order.get("client_order_id") != client_id:
        raise RuntimeError("Daily exit acknowledgment did not match the session order")
    return f"{symbol}: PAPER exit request acknowledged, broker status {order.get('status', 'unknown')}"


if __name__ == "__main__":
    now = lambda: datetime.now(CENTRAL)
    enabled = (os.environ.get("GITHUB_EVENT_NAME") == "schedule"
               and os.environ.get("GITHUB_REF") == "refs/heads/main"
               and os.environ.get("BOT1_DAILY_EXIT_ENABLED") == "true")
    print(run(now(), enabled, os.environ.get("BOT1_PAPER_EXPECTED_ACCOUNT_ID"), current_time=now))
