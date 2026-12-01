"""Manual GET-only swing PAPER audit. No broker writes, no trading certification."""
import json
import os
import sys
from pathlib import Path
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked
from intraday_alpaca_paper_reconciliation_diagnostic import compare_snapshot


def audit(env=None, snapshot_path="docs/data/alpaca_paper.json",
          transport_factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0" or env.get("SWING_PAPER_READONLY_AUDIT") != "YES":
        raise PaperReadOnlyBlocked("audit_not_authorized")
    intraday_expected = env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "").strip()
    if not intraday_expected:
        raise PaperReadOnlyBlocked("intraday_expected_account_missing")
    transport = transport_factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict) or not isinstance(account.get("id"), str) or not account["id"]:
        raise PaperReadOnlyBlocked("invalid_swing_account")
    if intraday_expected in (account.get("id"), account.get("account_number")):
        raise PaperReadOnlyBlocked("swing_credentials_match_intraday_account")
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    orders = fetch_paper_evidence("/v2/orders",
        {"status": "open", "limit": 100, "nested": "true"}, transport=transport)
    if not isinstance(positions, list) or not isinstance(orders, list) or len(orders) > 100:
        raise PaperReadOnlyBlocked("invalid_broker_inventory")
    with Path(snapshot_path).open(encoding="utf-8") as handle:
        snapshot = json.load(handle)
    comparison = compare_snapshot(snapshot, positions)
    seen = set()
    for order in orders:
        if not isinstance(order, dict) or not isinstance(order.get("id"), str) or not order["id"]:
            raise PaperReadOnlyBlocked("invalid_open_order")
        if order["id"] in seen:
            raise PaperReadOnlyBlocked("duplicate_open_order")
        seen.add(order["id"])
    # A sell stop is visible evidence, not a guarantee of full protective coverage.
    # Nested child orders may appear as legs and require separate validation.
    visible_stop_symbols = set()
    for order in orders:
        if (order.get("side") == "sell" and order.get("type") in ("stop", "stop_limit", "trailing_stop")
                and isinstance(order.get("symbol"), str)):
            visible_stop_symbols.add(order["symbol"])
        for leg in order.get("legs") or []:
            if isinstance(leg, dict) and leg.get("side") == "sell" and leg.get("type") in ("stop", "stop_limit", "trailing_stop") and isinstance(leg.get("symbol"), str) and leg.get("status") in ("new", "accepted", "pending_new", "partially_filled", "held"):
                visible_stop_symbols.add(leg["symbol"])
    comparison.update({
        "distinct_from_intraday_expected": True,
        "open_order_sample_count": len(orders),
        "open_order_history_complete": len(orders) < 100,
        "visible_stop_symbols": sorted(visible_stop_symbols),
        "positions_without_visible_stop": sorted(
            p["symbol"] for p in positions
            if isinstance(p, dict) and isinstance(p.get("symbol"), str)
            and p["symbol"] not in visible_stop_symbols),
        "protective_stops_verified": False,
        "trading_certified": False,
        "execution_enabled": False,
    })
    return comparison


if __name__ == "__main__":
    try:
        result = audit()
    except Exception:
        print("Swing PAPER audit: BLOCKED (details withheld)")
        sys.exit(1)
    print("Swing PAPER audit: READ ONLY; NOT TRADING CERTIFIED")
    print("Swing account differs from configured intraday expected identity: YES")
    print("Snapshot positions:", result["snapshot_positions"])
    print("Live swing positions:", result["broker_positions"])
    print("Quantity mismatch symbols:", ", ".join(result["quantity_discrepancy_symbols"]) or "none")
    print("Open orders sampled:", result["open_order_sample_count"])
    print("Visible stop symbols:", ", ".join(result["visible_stop_symbols"]) or "none")
    print("Positions without visible stop:", ", ".join(result["positions_without_visible_stop"]) or "none")
    print("Stop coverage, fills and full history: NOT CERTIFIED")
