"""Fail-closed, read-only end-of-day PAPER liquidation decision planner.

This module NEVER cancels orders or submits liquidation orders.
The output is a proposed sequence requiring an independently verified executor.
"""
from datetime import datetime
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
