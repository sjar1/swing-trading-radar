"""Offline PAPER broker evidence collection; no order submission or certification."""
from intraday_alpaca_paper_readonly import (
    PaperReadOnlyBlocked, fetch_paper_evidence, fetch_all_paper_orders,
)


def collect_paper_snapshot(transport, expected_account_id, max_order_pages=10):
    if not isinstance(expected_account_id, str) or not expected_account_id.strip():
        raise PaperReadOnlyBlocked("expected_account_missing")
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict):
        raise PaperReadOnlyBlocked("invalid_account")
    actual = account.get("id")
    number = account.get("account_number")
    if expected_account_id not in (actual, number):
        raise PaperReadOnlyBlocked("account_identity_mismatch")
    orders = fetch_all_paper_orders(transport, max_pages=max_order_pages)
    if not orders["complete"]:
        raise PaperReadOnlyBlocked("incomplete_order_history")
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    if not isinstance(positions, list):
        raise PaperReadOnlyBlocked("invalid_positions")
    seen = set()
    for position in positions:
        if not isinstance(position, dict) or not isinstance(position.get("symbol"), str) or not position["symbol"]:
            raise PaperReadOnlyBlocked("invalid_position")
        if position["symbol"] in seen:
            raise PaperReadOnlyBlocked("duplicate_position")
        seen.add(position["symbol"])
    return {
        "account_identity_verified": True,
        "order_pages_complete": True,
        "order_count": len(orders["orders"]),
        "position_count": len(positions),
        "fills_reconciled": False,
        "lifetime_history_verified": False,
        "protective_exits_verified": False,
        "certified": False,
        "entry_permitted": False,
        "execution_enabled": False,
    }
