"""Scheduled Bot 1 opening exit preview. All Alpaca requests are GET."""
import json
import os
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN, ROUND_UP
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from alpaca_paper import BASE, request

CENTRAL = ZoneInfo("America/Chicago")
ACTIVE = {"new", "accepted", "held"}
FINAL = {"filled", "canceled", "expired", "rejected", "replaced"}
ORDER_FIELDS = ("id", "symbol", "side", "status", "qty", "filled_qty",
                "type", "time_in_force", "stop_price", "limit_price")


def number(value):
    value = Decimal(str(value))
    if not value.is_finite() or value <= 0:
        raise ValueError("invalid_price_or_quantity")
    return value


def propose(day, entry, original_stop, stop, target, bid, ask, previous, older, atr, stop_type):
    risk = entry - original_stop
    close = number(previous["c"])
    if risk <= 0 or bid > ask or bid <= stop or target <= stop:
        return {"skip": "invalid_risk_quote_or_exit_prices"}
    if stop_type == "stop" and close >= entry + risk and bid > entry:
        price = max(entry, number(previous["l"]) - Decimal("0.1") * atr)
        tick = Decimal("0.01") if price >= 1 else Decimal("0.0001")
        price = price.quantize(tick, rounding=ROUND_DOWN)
        if price >= stop + tick and price <= min(bid, target) - tick:
            return {"rule": "raise_stop", "current": str(stop), "proposed": str(price)}
    if day in (4, 5) and close < entry + risk / 2 and close < number(older["c"]):
        floor = max(entry + risk, number(previous["h"]), ask)
        tick = Decimal("0.01") if floor >= 1 else Decimal("0.0001")
        price = max(floor, ask + tick).quantize(tick, rounding=ROUND_UP)
        if price <= target - tick and price >= stop + tick:
            return {"rule": "bring_target_closer", "current": str(target), "proposed": str(price)}
    return {"skip": "no_valid_price_adjustment"}


def broker(path, **params):
    return request("GET", path + ("?" + urlencode(params) if params else ""))


def market(path, **params):
    req = Request("https://data.alpaca.markets" + path + "?" + urlencode(params),
                  method="GET", headers={"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
                                         "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]})
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def linked_pair(open_orders, history, symbol, quantity):
    evidence = {}
    for root in (*open_orders, *history):
        for item in (root, *(root.get("legs") or [])):
            if item.get("symbol") == symbol:
                fields = tuple(item.get(key) for key in ORDER_FIELDS)
                if not item.get("id") or evidence.setdefault(item["id"], fields) != fields:
                    return None
    working = {}
    for root in open_orders:
        for order in [root, *(root.get("legs") or [])]:
            if order.get("symbol") == symbol and order.get("status") not in FINAL:
                working[order["id"]] = order
    candidates = {}
    for root in [*open_orders, *history]:
        legs = root.get("legs") or []
        if root.get("order_class") == "oco":
            pair = [root, *legs]
        elif (root.get("order_class") == "bracket" and root.get("status") == "filled"
              and root.get("side") == "buy"):
            pair = legs
        else:
            continue
        if len(pair) != 2 or any(
            item.get("symbol") != symbol or item.get("side") != "sell"
            or item.get("time_in_force") != "gtc" or item.get("status") not in ACTIVE
            or Decimal(item["qty"]) - Decimal(item["filled_qty"]) != quantity
            for item in pair
        ):
            continue
        targets = [item for item in pair if item["type"] == "limit"]
        stops = [item for item in pair if item["type"] in {"stop", "stop_limit"}]
        if len(targets) != 1 or len(stops) != 1:
            continue
        target, stop = targets[0], stops[0]
        ids = {target["id"], stop["id"]}
        if len(ids) != 2 or target["id"] not in working or not working.keys() <= ids:
            continue
        if any(working.get(item["id"], item).get("status") != item["status"] for item in pair):
            continue
        candidates[target["id"], stop["id"]] = target, stop
    return next(iter(candidates.values())) if len(candidates) == 1 else None


def recover_metadata(position, pair, history):
    """Recover only an unchanged original stop on one fully matched bracket."""
    target, stop = pair
    ids = {target["id"], stop["id"]}
    parents = {order["id"]: order for order in history
               if order.get("id") and order.get("symbol") == position["symbol"]
               and order.get("side") == "buy" and order.get("status") == "filled"
               and order.get("order_class") == "bracket"
               and {leg.get("id") for leg in order.get("legs") or []} == ids}
    if len(parents) != 1:
        return None
    entry = next(iter(parents.values()))
    if (not entry.get("client_order_id") or not entry.get("filled_at")
            or number(entry["filled_qty"]) != number(position["qty"])
            or number(entry["filled_avg_price"]) != number(position["avg_entry_price"])
            or number(stop["stop_price"]) >= number(entry["filled_avg_price"])):
        return None
    current = broker("/v2/orders/" + quote(stop["id"], safe=""))
    if (current.get("replaces") or current.get("replaced_by")
            or any(current.get(key) != stop.get(key) for key in ORDER_FIELDS)):
        return None
    return {"client_order_id": entry["client_order_id"], "original_stop": stop["stop_price"]}


def evaluate(position, metadata, open_orders, dates, today):
    symbol = position["symbol"]
    quantity = number(position["qty"])
    if position.get("asset_class") != "us_equity" or position.get("side") != "long":
        return {"skip": "unsupported_position"}
    history = broker("/v2/orders", status="all", nested="true", symbols=symbol, limit=500)
    if len(history) >= 500:
        return {"skip": "order_history_incomplete"}
    pair = linked_pair(open_orders, history, symbol, quantity)
    if pair is None:
        return {"skip": "linked_exit_pair_unverified"}
    if not metadata:
        metadata = recover_metadata(position, pair, history)
        if metadata is None:
            return {"skip": "original_entry_metadata_unverified"}
    entry = broker("/v2/orders:by_client_order_id", client_order_id=metadata["client_order_id"])
    if (entry.get("symbol") != symbol or entry.get("side") != "buy" or entry.get("status") != "filled"
            or number(entry["filled_qty"]) < quantity
            or number(entry["filled_avg_price"]) != number(position["avg_entry_price"])):
        return {"skip": "entry_or_position_unverified"}
    filled = datetime.fromisoformat(entry["filled_at"]).astimezone(CENTRAL).date()
    if filled not in dates or filled >= today:
        return {"skip": "entry_session_ineligible_or_unverified"}
    day = sum(filled <= date <= today for date in dates)
    target, stop = pair
    if stop["type"] == "stop_limit" and number(target["limit_price"]) <= number(stop["limit_price"]):
        return {"holding_day": day, "skip": "invalid_stop_limit_relationship"}
    asset = quote(symbol, safe="")
    bars = market(f"/v2/stocks/{asset}/bars", timeframe="1Day", feed="iex",
                  start=dates[0].isoformat(), end=today.isoformat(), limit=200)["bars"]
    completed = [bar for bar in bars if datetime.fromisoformat(bar["t"]).date() < today]
    if len(completed) < 15 or [datetime.fromisoformat(bar["t"]).date() for bar in completed[-2:]] != dates[-3:-1]:
        return {"holding_day": day, "skip": "completed_bars_incomplete"}
    atr = None
    for older, current in zip(completed, completed[1:]):
        high, low, close = number(current["h"]), number(current["l"]), number(older["c"])
        range_ = max(high - low, abs(high - close), abs(low - close))
        atr = range_ if atr is None else (atr * 13 + range_) / 14
    latest = market(f"/v2/stocks/{asset}/quotes/latest", feed="iex")["quote"]
    now = datetime.now(CENTRAL)
    age = now - datetime.fromisoformat(latest["t"])
    if not timedelta(0) <= age <= timedelta(seconds=60):
        return {"holding_day": day, "skip": "stale_quote"}
    stop_price, target_price = number(stop["stop_price"]), number(target["limit_price"])
    result = propose(day, number(entry["filled_avg_price"]), number(metadata["original_stop"]),
                     stop_price, target_price, number(latest["bp"]), number(latest["ap"]),
                     completed[-1], completed[-2], atr, stop["type"])
    if (stop["type"] == "stop_limit" and result.get("rule") == "bring_target_closer"
            and number(result["proposed"]) <= number(stop["limit_price"])):
        result = {"skip": "target_below_stop_limit"}
    return {"holding_day": day, **result}


def main():
    now = datetime.now(CENTRAL)
    if not (now.weekday() < 5 and now.hour == 8 and 45 <= now.minute < 50):
        print("Read-only opening preview skipped: outside 8:45–8:49 a.m. Central")
        return
    if BASE != "https://paper-api.alpaca.markets":
        raise RuntimeError("PAPER endpoint required")
    expected = os.getenv("BOT1_PAPER_EXPECTED_ACCOUNT_ID")
    other = os.getenv("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID")
    account = broker("/v2/account")
    if not account.get("id") or (expected and account["id"] != expected) or (
        not expected and (not other or other in (account["id"], account.get("account_number")))):
        raise RuntimeError("Bot 1 PAPER identity unverified")
    print("Strict Bot 1 binding verified" if expected else "Read-only Swing credentials checked against Bot 2 binding")
    clock = broker("/v2/clock")
    if not clock.get("is_open") or abs((now - datetime.fromisoformat(clock["timestamp"])).total_seconds()) > 60:
        print("Read-only opening preview skipped: closed market or stale broker clock")
        return
    today = now.date()
    dates = [datetime.fromisoformat(item["date"]).date() for item in broker(
        "/v2/calendar", start=(today - timedelta(days=100)).isoformat(), end=today.isoformat())]
    if len(dates) < 16 or dates[-1] != today:
        raise RuntimeError("Trading session calendar incomplete")
    orders = broker("/v2/orders", status="open", nested="true", limit=500)
    positions = broker("/v2/positions")
    if len(orders) >= 500:
        raise RuntimeError("Open order inventory incomplete")
    metadata_path = Path("docs/data/entry_metadata.json")
    records = json.loads(metadata_path.read_text()).get("entries", {}) if metadata_path.exists() else {}
    print(f"GET-only preview reached Alpaca PAPER at {datetime.now(CENTRAL).isoformat()}")
    for position in positions:
        symbol = position["symbol"]
        if datetime.now(CENTRAL) >= now.replace(minute=50, second=0, microsecond=0):
            print(json.dumps({"symbol": symbol, "skip": "execution_window_elapsed"}))
            continue
        try:
            result = evaluate(position, records.get(symbol), orders, dates, today)
        except (ArithmeticError, KeyError, TypeError, ValueError, RuntimeError, OSError):
            result = {"skip": "broker_or_market_evidence_unavailable"}
        print(json.dumps({"symbol": symbol, **result}))


if __name__ == "__main__":
    main()
