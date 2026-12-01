"""Manual PAPER broker inventory probe; no trade execution or certification.

Only collects aggregate counts. Order history is deliberately a bounded sample:
a single page is NOT proof of complete history, even if short.
"""
import os
import sys
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked, fetch_paper_evidence


def inspect_paper_inventory(env=None, transport_factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0":
        raise PaperReadOnlyBlocked("orders_must_be_disabled")
    if env.get("ALPACA_PAPER_INVENTORY_PROBE") != "YES":
        raise PaperReadOnlyBlocked("explicit_inventory_opt_in_required")
    expected = env.get("ALPACA_PAPER_EXPECTED_ACCOUNT_ID", "").strip()
    if not expected:
        raise PaperReadOnlyBlocked("expected_account_missing")
    transport = transport_factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict) or expected not in (account.get("id"), account.get("account_number")):
        raise PaperReadOnlyBlocked("account_identity_mismatch")
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    if not isinstance(positions, list):
        raise PaperReadOnlyBlocked("invalid_positions")
    symbols = set()
    for item in positions:
        if not isinstance(item, dict) or not isinstance(item.get("symbol"), str) or not item["symbol"]:
            raise PaperReadOnlyBlocked("invalid_position")
        if item["symbol"] in symbols:
            raise PaperReadOnlyBlocked("duplicate_position")
        symbols.add(item["symbol"])
    orders = fetch_paper_evidence("/v2/orders",
        {"status": "all", "limit": 100, "direction": "desc", "nested": "true"},
        transport=transport)
    if not isinstance(orders, list) or len(orders) > 100:
        raise PaperReadOnlyBlocked("invalid_orders_page")
    order_ids = set()
    for order in orders:
        if not isinstance(order, dict) or not isinstance(order.get("id"), str) or not order["id"]:
            raise PaperReadOnlyBlocked("invalid_order")
        if order["id"] in order_ids:
            raise PaperReadOnlyBlocked("duplicate_order")
        order_ids.add(order["id"])
    return {
        "account_identity_verified": True,
        "position_count": len(positions),
        "sampled_order_count": len(orders),
        "order_history_complete": False,
        "fills_reconciled": False,
        "protective_exits_verified": False,
        "bot_records_compared": False,
        "certified": False,
        "entry_permitted": False,
        "execution_enabled": False,
    }


if __name__ == "__main__":
    try:
        result = inspect_paper_inventory()
    except Exception:
        print("PAPER inventory probe: BLOCKED (details intentionally withheld)")
        sys.exit(1)
    print("PAPER inventory probe: VERIFIED; not reconciled or trading certified")
    print("Positions observed:", result["position_count"])
    print("Recent orders sampled:", result["sampled_order_count"])
    print("Full history, fills, protective exits and bot comparison: NOT VERIFIED")
