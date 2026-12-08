"""Explicit, read-only Alpaca PAPER snapshot collection. Never places orders.

Run locally only with ALPACA_PAPER_API_KEY and ALPACA_PAPER_SECRET_KEY.
The CI suite uses injected fake transport and never accesses a broker.
No raw broker records or credentials are printed or uploaded.
"""
import json
import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode, urlsplit, parse_qs
from urllib.request import Request, urlopen

PAPER_HOST = "https://paper-api.alpaca.markets"
MAX_PAGES = 50


def fetch_json(path, *, key, secret, transport=None):
    parsed = urlsplit(path)
    allowed = parsed.path == "/v2/positions" and not parsed.query
    if parsed.path == "/v2/orders":
        params = parse_qs(parsed.query, keep_blank_values=True)
        allowed = (set(params) == {"status", "limit", "nested", "direction"} or
                   set(params) == {"status", "limit", "nested", "direction", "until"})
        allowed = allowed and all(len(v) == 1 for v in params.values())
        allowed = allowed and all(params.get(k) == [v] for k, v in
                                  {"status": "all", "limit": "500",
                                   "nested": "true", "direction": "desc"}.items())
        allowed = allowed and ("until" not in params or bool(params["until"][0]))
    if (not allowed or parsed.scheme or parsed.netloc or parsed.fragment or
            chr(10) in path or chr(13) in path):
        raise ValueError("Invalid PAPER read path")
    request = Request(
        PAPER_HOST + path,
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                 "Accept": "application/json"},
        method="GET",
    )
    if transport is None:
        transport = urlopen
    with transport(request, timeout=15) as response:
        return json.load(response)


def collect(*, key, secret, transport=None, now=None):
    if not isinstance(key, str) or not isinstance(secret, str) or not key.strip() or not secret.strip():
        raise ValueError("Dedicated PAPER credentials required")
    if any(ch in key + secret for ch in (chr(13), chr(10))):
        raise ValueError("Invalid PAPER credential header characters")
    positions = fetch_json("/v2/positions", key=key, secret=secret, transport=transport)
    if not isinstance(positions, list):
        raise ValueError("Invalid positions response")
    seen_symbols = set()
    for position in positions:
        if not isinstance(position, dict):
            raise ValueError("Malformed PAPER position record")
        symbol = position.get("symbol")
        if not isinstance(symbol, str) or not symbol.strip():
            raise ValueError("PAPER position symbol missing")
        if symbol in seen_symbols:
            raise ValueError("Duplicate PAPER position symbol")
        seen_symbols.add(symbol)
        try:
            qty = Decimal(str(position.get("qty", "")))
        except (InvalidOperation, ValueError):
            raise ValueError("Invalid PAPER position quantity") from None
        if not qty.is_finite() or qty <= 0:
            raise ValueError("Invalid PAPER position quantity")
    orders = []
    seen_ids = set()
    previous_cursor = None
    previous_cursor_time = None
    for page in range(MAX_PAGES):
        params = {"status": "all", "limit": "500", "nested": "true", "direction": "desc"}
        if orders:
            params["until"] = orders[-1].get("submitted_at", "")
            if not params["until"]:
                raise ValueError("Order history pagination cursor missing")
        batch = fetch_json("/v2/orders?" + urlencode(params), key=key, secret=secret, transport=transport)
        if not isinstance(batch, list):
            raise ValueError("Invalid orders response")
        if previous_cursor is not None and not batch:
            raise ValueError("Empty broker order page after full page; completeness unverified")
        previous_timestamp = None
        for order in batch:
            if not isinstance(order, dict) or not order.get("id"):
                raise ValueError("Malformed broker order")
            if not isinstance(order.get("submitted_at"), str) or not order["submitted_at"]:
                raise ValueError("Broker order timestamp missing")
            timestamp = order["submitted_at"]
            try:
                parsed_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
            except ValueError:
                raise ValueError("Invalid broker order timestamp") from None
            if parsed_time.tzinfo is None:
                raise ValueError("Broker order timestamp lacks timezone")
            if previous_cursor_time is not None and parsed_time >= previous_cursor_time:
                raise ValueError("Overlapping or non-advancing broker order page")
            if previous_timestamp is not None and parsed_time > previous_timestamp:
                raise ValueError("Broker order page is not descending")
            previous_timestamp = parsed_time
            if order["id"] in seen_ids:
                raise ValueError("Duplicate broker order ID across pages")
            if order["id"] not in seen_ids:
                orders.append(order)
                seen_ids.add(order["id"])
        if len(batch) < 500:
            break
        if page == MAX_PAGES - 1:
            raise ValueError("Broker order history exceeds page cap")
        if not batch or not isinstance(batch[-1].get("submitted_at"), str):
            raise ValueError("Ambiguous broker order pagination")
        previous_cursor = batch[-1]["submitted_at"]
        previous_cursor_time = previous_timestamp
        if any(datetime.fromisoformat(o["submitted_at"].replace("Z", "+00:00")) ==
               previous_cursor_time for o in batch[:-1]):
            raise ValueError("Ambiguous timestamp boundary; full history unverified")
    return {"environment": "paper", "history_complete": False,
            "generated_at": (now or datetime.now(timezone.utc)).isoformat(),
            "positions": positions, "orders": orders,
            "entry_metadata": {},
            "collection_status": "UNVERIFIED_HISTORY_PAGINATION",
            "position_count": len(positions),
            "order_count": len(orders),
            "automatic_time_based_selling_enabled": False,
            "orders_submitted": 0}



def advisory_stop_visibility(positions, orders):
    """Counts only; an active stop is not proof of broker protection."""
    from short_hold_broker_history_reconciliation import ACTIVE, dec, flatten
    flat, conflicts = flatten(orders)
    if conflicts:
        return {"status": "UNVERIFIED_CONFLICTING_ORDER_RECORDS",
                "positions_with_visible_stop": 0,
                "positions_without_visible_stop": 0,
                "positions_with_ambiguous_stops": len(positions),
                "positions_with_visible_gtc_stop": 0,
                "positions_with_non_gtc_or_unknown_stop": 0}
    visible = missing = ambiguous = gtc = non_gtc = 0
    for position in positions:
        symbol = position["symbol"]
        qty = dec(position["qty"])
        candidates = [o for o in flat
                      if o.get("symbol") == symbol and o.get("side") == "sell"
                      and o.get("type") in ("stop", "stop_limit")
                      and o.get("status") in ACTIVE]
        if not candidates:
            missing += 1
            continue
        active_sells = [o for o in flat
                        if o.get("symbol") == symbol and o.get("side") == "sell"
                        and o.get("status") in ACTIVE]
        # A visible stop alone cannot establish coverage when other active sell
        # orders could independently consume or reserve the same shares.
        if (len(candidates) != 1
              or len(active_sells) > 2
              or any(o.get("type") not in ("stop", "stop_limit", "limit")
                     for o in active_sells)
              or dec(candidates[0].get("qty")) is None
              or dec(candidates[0].get("filled_qty")) is None
              or dec(candidates[0].get("filled_qty")) < 0
              or dec(candidates[0].get("stop_price")) is None
              or dec(candidates[0].get("stop_price")) <= 0
              or (dec(candidates[0].get("qty")) -
                  dec(candidates[0].get("filled_qty"))) != qty):
            ambiguous += 1
            continue
        visible += 1
        if candidates[0].get("time_in_force") == "gtc":
            gtc += 1
        else:
            non_gtc += 1
    return {"status": "ADVISORY_VISIBILITY_ONLY",
            "positions_with_visible_stop": visible,
            "positions_without_visible_stop": missing,
            "positions_with_ambiguous_stops": ambiguous,
            "positions_with_visible_gtc_stop": gtc,
            "positions_with_non_gtc_or_unknown_stop": non_gtc}

def main():
    # Do not persist account data to GitHub Actions logs or artifacts.
    snapshot = collect(key=os.getenv("ALPACA_PAPER_API_KEY"),
                       secret=os.getenv("ALPACA_PAPER_SECRET_KEY"))
    visibility = advisory_stop_visibility(snapshot["positions"], snapshot["orders"])
    print(json.dumps({"mode": "PAPER_READ_ONLY",
                      "positions_count": len(snapshot["positions"]),
                      "orders_count": len(snapshot["orders"]),
                      "stop_visibility": visibility,
                      "history_complete": False,
                      "protective_stop_verified": False,
                      "automatic_time_based_selling_enabled": False,
                      "orders_submitted": 0}))


if __name__ == "__main__":
    main()
