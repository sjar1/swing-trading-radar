"""Read-only comparison of the PAPER inventory with a stored swing snapshot.

This compares symbol and quantity only; it cannot prove account identity,
fill history, order completeness, or stop coverage. No broker write methods.
"""
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from intraday_alpaca_paper_inventory_probe import inspect_paper_inventory
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked, fetch_paper_evidence


def _qty(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise PaperReadOnlyBlocked("invalid_quantity") from None
    if not result.is_finite() or result < 0:
        raise PaperReadOnlyBlocked("invalid_quantity")
    return result


def compare_snapshot(snapshot, positions):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("positions"), list):
        raise PaperReadOnlyBlocked("invalid_snapshot")
    if not isinstance(positions, list):
        raise PaperReadOnlyBlocked("invalid_broker_positions")
    stored, live = {}, {}
    for entry in snapshot["positions"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("ticker"), str) or not entry["ticker"]:
            raise PaperReadOnlyBlocked("invalid_snapshot_position")
        symbol = entry["ticker"]
        if symbol in stored:
            raise PaperReadOnlyBlocked("duplicate_snapshot_position")
        stored[symbol] = _qty(entry.get("shares"))
    for entry in positions:
        if not isinstance(entry, dict) or not isinstance(entry.get("symbol"), str) or not entry["symbol"]:
            raise PaperReadOnlyBlocked("invalid_broker_position")
        symbol = entry["symbol"]
        if symbol in live:
            raise PaperReadOnlyBlocked("duplicate_broker_position")
        live[symbol] = _qty(entry.get("qty"))
    discrepancies = sorted(symbol for symbol in stored.keys() | live.keys()
                           if stored.get(symbol, Decimal(0)) != live.get(symbol, Decimal(0)))
    return {"snapshot_positions": len(stored), "broker_positions": len(live),
            "quantity_discrepancy_symbols": discrepancies,
            "position_match": not discrepancies, "same_account_proven": False,
            "historical_orders_reconciled": False, "protective_stops_verified": False,
            "trading_certified": False, "execution_enabled": False}


def run(env=None, snapshot_path="docs/data/alpaca_paper.json",
        transport_factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0" or env.get("ALPACA_PAPER_RECON_DIAGNOSTIC") != "YES":
        raise PaperReadOnlyBlocked("diagnostic_not_authorized")
    # Reuse the already tested account, positions, recent orders validation.
    inventory_env = dict(env, ALPACA_PAPER_INVENTORY_PROBE="YES")
    inventory = inspect_paper_inventory(inventory_env, transport_factory)
    # A fresh read is required because the inventory intentionally does not expose holdings.
    transport = transport_factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    if not isinstance(positions, list) or len(positions) != inventory["position_count"]:
        raise PaperReadOnlyBlocked("positions_changed_during_probe")
    with Path(snapshot_path).open(encoding="utf-8") as handle:
        snapshot = json.load(handle)
    result = compare_snapshot(snapshot, positions)
    result["snapshot_generated_at"] = snapshot.get("generated_at", "unknown")
    result["recent_orders_sampled"] = inventory["sampled_order_count"]
    return result


if __name__ == "__main__":
    try:
        result = run()
    except Exception:
        print("PAPER reconciliation diagnostic: BLOCKED (details withheld)")
        sys.exit(1)
    print("PAPER reconciliation diagnostic: READ ONLY, NOT CERTIFIED")
    print("Snapshot date:", result["snapshot_generated_at"])
    print("Snapshot positions:", result["snapshot_positions"])
    print("Broker positions:", result["broker_positions"])
    print("Recent broker orders sampled:", result["recent_orders_sampled"])
    print("Quantity mismatch symbols:", ", ".join(result["quantity_discrepancy_symbols"]) or "none")
    print("Account equivalence, full order history, fills and protective stops: NOT VERIFIED")
