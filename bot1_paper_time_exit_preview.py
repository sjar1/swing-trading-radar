import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode
from zoneinfo import ZoneInfo

import psycopg
from bot1_paper_exit_journal_preflight import verify
from alpaca_paper import BASE, request
from short_hold_broker_history_reconciliation import dec, flatten
from swing_split_stop_ledger import verify_split_stops

PAPER = "https://paper-api.alpaca.markets"
EASTERN = ZoneInfo("America/New_York")
FINAL = {"filled", "canceled", "expired", "rejected", "replaced"}
reads = 0


def get(path):
    global reads
    reads += 1
    return request("GET", path)


def main():
    now = datetime.now(timezone.utc)
    local = now.astimezone(ZoneInfo("America/Chicago"))
    scheduled = os.environ.get("GITHUB_EVENT_NAME") == "schedule"
    if scheduled and (local.hour != 14 or not 45 <= local.minute < 55):
        print("Scheduled preview skipped outside 2:45–2:55 p.m. Central")
        return
    expected = os.environ.get("BOT1_PAPER_EXPECTED_ACCOUNT_ID", "").strip()
    if BASE != PAPER or not expected or get("/v2/account").get("id") != expected:
        raise SystemExit("Dedicated Bot 1 PAPER account binding required")
    clock = get("/v2/clock")
    if scheduled and clock.get("is_open") is not True:
        print("Scheduled preview skipped because the PAPER market is closed")
        return

    def connect():
        return psycopg.connect(os.environ["BOT1_PAPER_EXIT_JOURNAL_DSN"],
                               connect_timeout=10)

    try:
        verify(connect)
        with connect() as db, db.transaction(), db.cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute("""
                SELECT symbol, action, client_id FROM bot1_paper_exit.intent
                ORDER BY created_at DESC LIMIT 501
            """)
            intents = cursor.fetchall()
    except (psycopg.Error, RuntimeError, ValueError):
        raise SystemExit("Bot 1 journal read-only check failed") from None
    if len(intents) > 500:
        raise SystemExit("Bot 1 journal reconciliation window incomplete")
    by_symbol = {}
    for symbol, action, client_id in intents:
        status = "cancel_intent_requires_order_reconciliation"
        if action != "cancel_exits":
            try:
                prior = get("/v2/orders:by_client_order_id?client_order_id="
                            + quote(client_id, safe=""))
            except RuntimeError as error:
                if not str(error).endswith("HTTP 404"):
                    raise SystemExit("Bot 1 journal broker lookup failed") from None
                status = "intent_not_found_at_broker"
            else:
                if prior.get("symbol") != symbol or prior.get("side") != "sell":
                    raise SystemExit("Journal and broker order identity mismatch")
                status = prior.get("status", "unknown_broker_status")
        by_symbol.setdefault(symbol, []).append({"action": action, "state": status})

    today = now.astimezone(EASTERN).date()
    positions = get("/v2/positions")
    open_orders = get("/v2/orders?status=open&limit=500&nested=true")
    history = get("/v2/orders?status=all&limit=500&nested=true&direction=desc")
    if any(not isinstance(rows, list) for rows in (positions, open_orders, history)):
        raise SystemExit("Incomplete broker snapshot")
    if max(len(open_orders), len(history)) >= 500:
        raise SystemExit("Broker order inventory may be truncated")
    calendar = get("/v2/calendar?" + urlencode({
        "start": str(today - timedelta(days=30)), "end": str(today)}))
    sessions = {row["date"]: row["close"] for row in calendar}
    date_key = today.isoformat()
    close = datetime.fromisoformat(f"{date_key}T{sessions[date_key]}").replace(
        tzinfo=EASTERN) if date_key in sessions else None
    if not sessions:
        raise SystemExit("Broker calendar unavailable")
    rows, conflicts = flatten(history)
    working, working_conflicts = flatten(open_orders)
    output = []
    for position in positions:
        if position.get("asset_class") != "us_equity" or position.get("side") != "long":
            continue
        symbol = position["symbol"]
        buys = [order for order in rows if order.get("symbol") == symbol
                and order.get("side") == "buy"
                and (dec(order.get("filled_qty")) or 0) > 0]
        row = {"ticker": symbol, "shares": position["qty"],
               "unrealized_pl": position.get("unrealized_pl")}
        if conflicts or working_conflicts:
            row["status"] = "blocked_conflicting_order_records"
        elif not buys or any(not order.get("filled_at") for order in buys):
            row["status"] = "blocked_missing_fill_timestamp"
        else:
            latest = max(datetime.fromisoformat(order["filled_at"].replace("Z", "+00:00"))
                         for order in buys)
            fill_date = latest.astimezone(EASTERN).date().isoformat()
            if latest > now or fill_date not in sessions:
                row["status"] = "blocked_fill_outside_verified_calendar"
            else:
                age = sum(fill_date <= key <= date_key for key in sessions)
                pending = any(o.get("symbol") == symbol and (
                    (o.get("side") == "buy" and o.get("status") not in FINAL)
                    or o.get("status") in {"pending_cancel", "pending_replace", "partially_filled"})
                    for o in working)
                blocks, coverage = verify_split_stops(position, open_orders, history,
                                                      include_exit_details=True, allow_single=True)
                row.update(latest_buy_date=fill_date, sessions_including_today=age,
                           due_by_close=age >= 3, pending_order_change=pending,
                           protective_coverage=coverage,
                           status=("below_age_threshold" if age < 3 else
                                   "blocked_pending_order_change" if pending else
                                   "blocked_exit_coverage" if not blocks else "review_only"))
        row["journal_intents"] = by_symbol.get(symbol, [])
        if row["journal_intents"]:
            row["status"] = "blocked_prior_intent_requires_reconciliation"
        output.append(row)
    print("PAPER TIME EXIT PREVIEW", json.dumps({
        "checked_at": now.isoformat(), "market_open": clock.get("is_open"),
        "session_close": close.isoformat() if close else None,
        "broker_gets": reads, "broker_writes": 0, "journal_writes": 0,
        "journal_intents_checked": len(intents), "positions": output}))


if __name__ == "__main__":
    main()
