"""GET-only PAPER broker preflight for four proposed stops. No order mutation."""
import json
import os
from datetime import datetime, timezone
from urllib.request import Request, urlopen

from short_hold_paper_history_collector import advisory_stop_visibility, collect
from paper_legacy_gtc_stop_plan import propose, validate_reference_quotes

DATA_HOST = "https://data.alpaca.markets"
SYMBOLS = ("SNAP", "NU", "LUNR", "WULF", "GRAB", "BBAI", "QBTS", "RGTI", "F", "RIOT", "CIFR")


def fetch_quotes(*, key, secret, transport=None):
    """Use latest SIP-independent IEX quotes; only bid and timestamp are retained."""
    if transport is None:
        transport = urlopen
    request = Request(
        DATA_HOST + "/v2/stocks/quotes/latest?symbols=" + "%2C".join(SYMBOLS) + "&feed=iex",
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                 "Accept": "application/json"},
        method="GET",
    )
    with transport(request, timeout=15) as response:
        payload = json.load(response)
    quotes = payload.get("quotes") if isinstance(payload, dict) else None
    if not isinstance(quotes, dict):
        raise ValueError("Invalid quote response")
    return {ticker: {"bid": quote.get("bp"), "ask": quote.get("ap"), "timestamp": quote.get("t")}
            for ticker, quote in quotes.items()
            if ticker in SYMBOLS and isinstance(quote, dict)}


def preflight(*, key, secret, broker_transport=None, quote_transport=None, now=None):
    snapshot = collect(key=key, secret=secret, transport=broker_transport, now=now)
    plan = propose(snapshot["positions"], snapshot["orders"])
    quotes = fetch_quotes(key=key, secret=secret, transport=quote_transport)
    gate = validate_reference_quotes(plan, quotes, now=now or datetime.now(timezone.utc))
    from short_hold_broker_history_reconciliation import ACTIVE, flatten
    order_rows, conflicts = flatten(snapshot["orders"])
    held = {p["symbol"] for p in snapshot["positions"]}
    # Report exit terms without broker IDs or account identifiers.
    open_exits = [
        {field: order.get(field) for field in
         ("symbol", "type", "qty", "filled_qty", "status", "time_in_force",
          "stop_price", "limit_price", "expires_at")}
        for order in order_rows
        if (order.get("symbol") in held or order.get("symbol") == "GRAB")
        and order.get("side") == "sell"
        and order.get("status") in ACTIVE
    ] if not conflicts else []
    exit_fields = ("side", "symbol", "type", "order_class", "qty", "filled_qty",
                   "status", "time_in_force", "stop_price", "limit_price", "expires_at",
                   "filled_avg_price", "filled_at", "canceled_at")
    linked_exits = [
        {"parent": {field: order.get(field) for field in exit_fields},
         "legs": [{field: leg.get(field) for field in exit_fields} for leg in order["legs"]]}
        for order in snapshot["orders"]
        if order.get("legs") and (order.get("symbol") == "CIFR" or (
            order.get("symbol") in held and any(
                leg.get("side") == "sell" and leg.get("status") in ACTIVE
                for leg in order["legs"])
        ))
    ] if not conflicts else []
    return {
        "mode": "PAPER_READ_ONLY", "history_complete": False,
        "protective_stop_verified": False, "ready_to_submit": False,
        "orders_submitted": 0, "orders_cancelled": 0,
        "public_iex_bids": quotes,
        "open_exits": open_exits,
        "linked_exits": linked_exits,
        "cifr_sell_history": [
            {field: order.get(field) for field in exit_fields}
            for order in order_rows
            if order.get("symbol") == "CIFR" and order.get("side") == "sell"
        ] if not conflicts else [],
        "position_quantities": {p["symbol"]: p["qty"] for p in snapshot["positions"]},
        "exit_records_conflict": bool(conflicts),
        "quote_feed": "iex", "positions_count": len(snapshot["positions"]),
        "order_records_count": len(snapshot["orders"]),
        "stop_visibility": advisory_stop_visibility(snapshot["positions"], snapshot["orders"]),
        "proposals": [
            {"ticker": p["ticker"], "position_status": p["status"],
             "quote_check": next((q["reason"] for q in gate["rows"]
                                  if q["ticker"] == p["ticker"]), "MISSING"),
             "ready_to_submit": False}
            for p in plan["proposals"]
        ],
        "warning": "IEX quotes may be delayed or absent; no live order approval. Broker history completeness unverified.",
    }


def main():
    key = os.environ.get("ALPACA_PAPER_API_KEY")
    secret = os.environ.get("ALPACA_PAPER_SECRET_KEY")
    if not key or not secret:
        raise RuntimeError("Dedicated PAPER credentials missing")
    result = preflight(key=key, secret=secret)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
