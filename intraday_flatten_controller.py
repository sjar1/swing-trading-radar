"""Fail-closed, read-only end-of-day PAPER liquidation decision planner.

This module NEVER cancels orders or submits liquidation orders.
The output is a proposed sequence requiring an independently verified executor.
"""
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo
from decimal import Decimal, InvalidOperation
from intraday_calendar import verify_clock, CalendarBlocked

PREFIX = "intraday-"
ACTIVE = frozenset(("new","accepted","pending_new","partially_filled",
                    "pending_cancel","pending_replace","held","accepted_for_bidding"))
TERMINAL = frozenset(("filled","canceled","expired","rejected","replaced","done_for_day"))

def liquidation_plan(calendar_day, broker_clock, now, positions, open_orders,
                     ledger, account_is_dedicated=False):
    base = {"mode":"PAPER_READ_ONLY","execution_enabled":False,
            "cancel_order_ids":[],"close_symbols":[],"blocked":True}
    if not account_is_dedicated:
        return {**base,"reason":"dedicated_account_not_verified"}
    try:
        window=verify_clock(calendar_day,broker_clock,now)
    except (CalendarBlocked,ValueError,TypeError):
        return {**base,"reason":"calendar_unverified"}
    if not window["flatten_due"]:
        return {**base,"reason":"outside_flatten_window","window":window}
    if not isinstance(positions,list) or not isinstance(open_orders,list):
        return {**base,"reason":"invalid_broker_snapshot"}
    if not isinstance(ledger,dict) or ledger.get("version")!=1 or ledger.get("session_date")!=window["date"] or not isinstance(ledger.get("entries"),dict):
        return {**base,"reason":"durable_ledger_unverified"}
    ids=set()
    for order in open_orders:
        if not isinstance(order,dict) or not order.get("id") or not order.get("symbol") or not isinstance(order.get("client_order_id"),str):
            return {**base,"reason":"incomplete_open_order"}
        if order["id"] in ids:
            return {**base,"reason":"duplicate_order_id"}
        ids.add(order["id"])
        if order.get("status") not in ACTIVE:
            return {**base,"reason":"unexpected_open_order_status"}
        if not order["client_order_id"].startswith(PREFIX):
            return {**base,"reason":"unowned_open_order"}
    symbols=set()
    for position in positions:
        if not isinstance(position,dict) or not position.get("symbol"):
            return {**base,"reason":"invalid_position"}
        symbol=position["symbol"]
        if symbol in symbols:
            return {**base,"reason":"duplicate_position"}
        symbols.add(symbol)
        # An order ledger without a fill-to-position attribution cannot prove
        # ownership or quantity, even in a dedicated account.
        return {**base,"reason":"position_fill_attribution_unverified"}
    return {**base,"reason":"no_positions",
            "cancel_order_ids":[o["id"] for o in open_orders],
            "close_symbols":[],"window":window}


def rehearse_pilot_exit(*, calendar_day, broker_clock, now, bound_account,
                        entry, protective_order_ids, before, after_cancel, after_exit):
    """Validate a one-position exit rehearsal from mocked broker observations."""
    base = {"verified": False, "execution_enabled": False, "orders_submitted": 0}
    try:
        window = verify_clock(calendar_day, broker_clock, now)
    except (CalendarBlocked, ValueError, TypeError):
        return {**base, "reason": "calendar_unverified"}
    if not window["flatten_due"]:
        return {**base, "reason": "outside_flatten_window"}
    if not isinstance(bound_account, str) or not bound_account.strip():
        return {**base, "reason": "account_unverified"}
    for snapshot in (before, after_cancel, after_exit):
        if (not isinstance(snapshot, dict) or snapshot.get("account_id") != bound_account
                or not isinstance(snapshot.get("positions"), list)
                or not isinstance(snapshot.get("open_orders"), list)):
            return {**base, "reason": "account_or_inventory_unverified"}

    if (not isinstance(entry, dict) or entry.get("account_id") != bound_account
            or entry.get("side") != "buy" or entry.get("status") != "filled"
            or not isinstance(entry.get("id"), str) or not entry["id"]
            or not isinstance(entry.get("symbol"), str) or not entry["symbol"]):
        return {**base, "reason": "entry_fill_unverified"}
    try:
        qty = Decimal(str(entry.get("filled_qty")))
    except InvalidOperation:
        return {**base, "reason": "entry_fill_unverified"}
    if not qty.is_finite() or qty != 1:
        return {**base, "reason": "entry_fill_unverified"}

    symbol = entry["symbol"]
    for snapshot in (before, after_cancel):
        positions = snapshot["positions"]
        if len(positions) != 1 or not isinstance(positions[0], dict):
            return {**base, "reason": "position_attribution_unverified"}
        position = positions[0]
        try:
            quantity = Decimal(str(position.get("qty")))
        except InvalidOperation:
            return {**base, "reason": "position_attribution_unverified"}
        if position.get("symbol") != symbol or not quantity.is_finite() or quantity != qty:
            return {**base, "reason": "position_attribution_unverified"}

    if (not isinstance(protective_order_ids, (set, frozenset))
            or not protective_order_ids
            or not all(isinstance(order_id, str) and order_id for order_id in protective_order_ids)):
        return {**base, "reason": "open_order_ownership_unverified"}
    seen = set()
    for order in before["open_orders"]:
        if (not isinstance(order, dict) or not isinstance(order.get("id"), str)
                or order["id"] in seen or order["id"] not in protective_order_ids
                or order.get("symbol") != symbol or order.get("side") != "sell"
                or not isinstance(order.get("status"), str) or order["status"] not in ACTIVE):
            return {**base, "reason": "open_order_ownership_unverified"}
        seen.add(order["id"])

    if after_cancel["open_orders"]:
        return {**base, "reason": "cancellation_unconfirmed"}
    if after_exit["positions"] or after_exit["open_orders"]:
        return {**base, "reason": "account_not_flat"}
    exit_fill = after_exit.get("exit_fill")
    if (not isinstance(exit_fill, dict) or exit_fill.get("account_id") != bound_account
            or exit_fill.get("symbol") != symbol or exit_fill.get("side") != "sell"
            or exit_fill.get("status") != "filled"
            or not isinstance(exit_fill.get("id"), str) or not exit_fill["id"]
            or exit_fill["id"] == entry["id"] or exit_fill["id"] in protective_order_ids):
        return {**base, "reason": "exit_fill_unverified"}
    try:
        exit_quantity = Decimal(str(exit_fill.get("filled_qty")))
    except InvalidOperation:
        return {**base, "reason": "exit_fill_unverified"}
    if not exit_quantity.is_finite() or exit_quantity != qty:
        return {**base, "reason": "exit_fill_unverified"}
    return {**base, "verified": True, "reason": "mock_exit_reconciled"}


def pilot_exit_plan(*, calendar_day, broker_clock, now, bound_account, account_id,
                    intent, parent, positions, open_orders, supervised_early_exit=False):
    """Propose exit actions from one fresh Bot 2 broker and ledger snapshot."""
    blocked = {"execution_enabled": False, "cancel_order_ids": [], "close": None}
    try:
        window = verify_clock(calendar_day, broker_clock, now)
    except (CalendarBlocked, ValueError, TypeError):
        return {**blocked, "reason": "calendar_unverified"}
    if window["past_close"] or not (
        window["flatten_due"] or (supervised_early_exit is True and window["entry_allowed"])
    ):
        return {**blocked, "reason": "outside_flatten_window"}
    if not isinstance(bound_account, str) or not bound_account or account_id != bound_account:
        return {**blocked, "reason": "account_binding_mismatch"}
    if not isinstance(intent, dict) or intent.get("account_id") != bound_account or intent.get("state") != "filled":
        return {**blocked, "reason": "durable_fill_unverified"}

    parent_id = intent.get("broker_order_id")
    symbol = intent.get("symbol")
    client_id = intent.get("client_order_id")
    if (not all(isinstance(value, str) and value for value in (parent_id, symbol, client_id))
            or not isinstance(parent, dict) or parent.get("id") != parent_id
            or parent.get("client_order_id") != client_id or parent.get("symbol") != symbol
            or parent.get("side") != "buy" or parent.get("order_class") != "bracket"
            or parent.get("status") != "filled"):
        return {**blocked, "reason": "broker_entry_mismatch"}
    if (not isinstance(positions, list) or len(positions) != 1
            or not isinstance(positions[0], dict) or positions[0].get("symbol") != symbol):
        return {**blocked, "reason": "position_attribution_unverified"}
    try:
        entry_qty = Decimal(str(parent.get("filled_qty")))
        position_qty = Decimal(str(positions[0].get("qty")))
    except InvalidOperation:
        return {**blocked, "reason": "position_attribution_unverified"}
    if not entry_qty.is_finite() or not position_qty.is_finite() or entry_qty != 1 or position_qty != 1:
        return {**blocked, "reason": "position_attribution_unverified"}

    legs = parent.get("legs")
    if not isinstance(legs, list) or len(legs) != 2 or not isinstance(open_orders, list):
        return {**blocked, "reason": "protective_inventory_unverified"}
    seen, active, held = set(), set(), set()
    for leg in legs:
        if not isinstance(leg, dict):
            return {**blocked, "reason": "protective_inventory_unverified"}
        leg_id, status = leg.get("id"), leg.get("status")
        if (not isinstance(leg_id, str) or not leg_id or leg_id == parent_id or leg_id in seen
                or leg.get("symbol") != symbol or leg.get("side") != "sell"
                or not isinstance(status, str) or status not in (ACTIVE | {"canceled", "expired"})):
            return {**blocked, "reason": "protective_inventory_unverified"}
        try:
            filled = Decimal(str(leg.get("filled_qty")))
        except InvalidOperation:
            return {**blocked, "reason": "protective_fill_unverified"}
        if not filled.is_finite() or filled != 0:
            return {**blocked, "reason": "protective_fill_unverified"}
        seen.add(leg_id)
        if status in ACTIVE:
            active.add(leg_id)
        if status == "held":
            held.add(leg_id)

    open_ids = set()
    for order in open_orders:
        if not isinstance(order, dict) or not isinstance(order.get("id"), str):
            return {**blocked, "reason": "protective_inventory_unverified"}
        order_id = order["id"]
        if order_id in open_ids or order_id not in active:
            return {**blocked, "reason": "open_order_ownership_unverified"}
        open_ids.add(order_id)
    # A linked held leg can be absent from the flat open-order list.
    # Cancel only orders visible in that list. Never propose a sell while
    # the nested parent still reports any live or held leg.
    if (active - open_ids) - held or (active and not open_ids):
        return {**blocked, "reason": "protective_inventory_unverified"}
    if open_ids:
        return {**blocked, "reason": "protective_cancellation_required", "cancel_order_ids": sorted(open_ids)}
    return {**blocked, "reason": "verified_position_ready_for_exit_review",
            "close": {"symbol": symbol, "qty": "1", "side": "sell"}}


def read_pilot_exit_plan(*, connection_factory, paper_get, client_order_id, now, supervised_early_exit=False):
    """Read a scoped ledger intent and fresh PAPER inventory for exit review."""
    blocked = {"execution_enabled": False, "cancel_order_ids": [], "close": None}
    if (not isinstance(client_order_id, str) or not client_order_id.startswith(PREFIX)
            or not isinstance(now, datetime) or now.utcoffset() is None):
        return {**blocked, "reason": "invalid_pilot_exit_request"}

    session_date = now.astimezone(ZoneInfo("America/New_York")).date()
    stage = "paper_account_unavailable"
    try:
        account = paper_get("/v2/account")
        account_id = account.get("id") if isinstance(account, dict) else None
        if not isinstance(account_id, str) or not account_id.strip():
            return {**blocked, "reason": "account_binding_mismatch"}

        stage = "pilot_ledger_unavailable"
        with connection_factory() as conn, conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""
                SELECT i.state, i.broker_order_id, i.symbol
                FROM bot2_paper.account_binding AS binding
                JOIN bot2_paper.sessions AS s ON s.account_id = binding.account_id
                JOIN bot2_paper.order_intents AS i
                    ON i.account_id = s.account_id AND i.session_date = s.session_date
                WHERE binding.singleton AND binding.account_id = %s
                    AND s.session_date = %s AND s.trading_blocked = TRUE
                    AND i.client_order_id = %s
            """, (account_id, session_date, client_order_id))
            row = cur.fetchone()
        if not row or row[0] != "filled" or not isinstance(row[1], str) or not row[1]:
            return {**blocked, "reason": "durable_fill_unverified"}
        state, parent_id, symbol = row

        stage = "paper_inventory_unavailable"
        day = session_date.isoformat()
        clock = paper_get("/v2/clock")
        days = paper_get(f"/v2/calendar?start={day}&end={day}")
        if not isinstance(days, list) or len(days) != 1:
            return {**blocked, "reason": "calendar_unverified"}
        timestamp = clock.get("timestamp") if isinstance(clock, dict) else None
        if not isinstance(timestamp, str):
            return {**blocked, "reason": "calendar_unverified"}
        broker_now = datetime.fromisoformat(timestamp)
        if broker_now.utcoffset() is None or abs((broker_now - now).total_seconds()) > 60:
            return {**blocked, "reason": "broker_clock_stale"}
        parent = paper_get(f"/v2/orders/{quote(parent_id, safe='')}?nested=true")
        positions = paper_get("/v2/positions")
        orders = paper_get("/v2/orders?status=open&limit=500&nested=false")
        if not isinstance(orders, list) or len(orders) >= 500:
            return {**blocked, "reason": "protective_inventory_unverified"}
    except Exception:
        return {**blocked, "reason": stage}

    return pilot_exit_plan(
        calendar_day=days[0], broker_clock=clock, now=broker_now,
        bound_account=account_id, account_id=account_id,
        intent={"account_id": account_id, "state": state, "broker_order_id": parent_id,
                "client_order_id": client_order_id, "symbol": symbol},
        parent=parent, positions=positions, open_orders=orders,
        supervised_early_exit=supervised_early_exit is True and client_order_id in (
            'intraday-pilot-2026-12-15-wide', 'intraday-pilot-2026-12-15-retest', 'intraday-pilot-2026-12-15', 'intraday-pilot-2026-12-16', 'intraday-pilot-2026-12-17',
        ) and (
            client_order_id == 'intraday-pilot-' + day
            or (day == '2026-12-15' and client_order_id in (
                'intraday-pilot-2026-12-15-retest', 'intraday-pilot-2026-12-15-wide',
            ))
        ),
    )
