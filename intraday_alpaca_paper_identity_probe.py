"""Manual, opt-in Alpaca PAPER account identity probe (never an order).

Not invoked by CI. Reads credentials only from environment and prints no
account identifiers, positions, orders, fills, balances or secret values.
"""
import os
import sys
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import PaperReadOnlyBlocked, fetch_paper_evidence


def probe(env=None, transport_factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0":
        raise PaperReadOnlyBlocked("orders_must_be_disabled")
    if env.get("ALPACA_PAPER_READONLY_PROBE") != "YES":
        raise PaperReadOnlyBlocked("explicit_probe_opt_in_required")
    expected = env.get("ALPACA_PAPER_EXPECTED_ACCOUNT_ID", "").strip()
    if not expected:
        raise PaperReadOnlyBlocked("expected_account_missing")
    transport = transport_factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict):
        raise PaperReadOnlyBlocked("invalid_account")
    if expected not in (account.get("id"), account.get("account_number")):
        raise PaperReadOnlyBlocked("account_identity_mismatch")
    return {"paper_account_identity_verified": True, "broker_writes": 0,
            "fills_reconciled": False, "certified": False, "execution_enabled": False}


if __name__ == "__main__":
    try:
        probe()
    except Exception:
        print("PAPER read-only identity probe: BLOCKED (details intentionally withheld)")
        sys.exit(1)
    print("PAPER read-only identity probe: VERIFIED (not trading certified)")
