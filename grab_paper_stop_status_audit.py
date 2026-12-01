"""Read-only verification of the previously acknowledged GRAB PAPER stop."""
import os
import sys
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked

CLIENT_ID = "grab-139-stop-265-20261201-once"

def verify(env=None, transport_factory=make_authenticated_paper_transport):
    env = os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS") != "0" or env.get("GRAB_STOP_STATUS_AUDIT") != "YES":
        raise PaperReadOnlyBlocked("status_audit_not_authorized")
    expected = env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "").strip()
    if not expected: raise PaperReadOnlyBlocked("expected_intraday_identity_missing")
    transport = transport_factory(env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY"))
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict) or not account.get("id") or expected in (account.get("id"), account.get("account_number")):
        raise PaperReadOnlyBlocked("swing_account_not_verified")
    # Query exact immutable client ID, not a paginated sample.
    order = fetch_paper_evidence("/v2/orders:by_client_order_id", {"client_order_id": CLIENT_ID}, transport)
    if not isinstance(order, dict) or order.get("client_order_id") != CLIENT_ID:
        raise PaperReadOnlyBlocked("order_identity_mismatch")
    if any((order.get("symbol") != "GRAB", order.get("side") != "sell", order.get("type") != "stop",
            str(order.get("qty")) != "139", str(order.get("stop_price")) != "2.65",
            order.get("time_in_force") != "gtc")):
        raise PaperReadOnlyBlocked("order_terms_mismatch")
    status = order.get("status")
    if status not in {"new", "accepted", "pending_new", "partially_filled", "filled", "canceled", "expired", "rejected", "done_for_day", "pending_cancel", "pending_replace", "replaced", "stopped", "suspended", "calculated", "accepted_for_bidding"}:
        raise PaperReadOnlyBlocked("unknown_order_status")
    return status

if __name__ == "__main__":
    try:
        status = verify()
        print("GRAB PAPER stop broker status:", status)
        print("Read-only check; no order modifications. Status alone does not prove complete protection.")
    except Exception:
        print("GRAB PAPER stop status audit: BLOCKED; inspect Alpaca PAPER Orders.")
        sys.exit(1)
