"""Single-purpose, manual Alpaca PAPER GRAB stop submission; fail closed."""
import json
import os
import ssl
import sys
from decimal import Decimal
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked

CLIENT_ID = "grab-139-stop-265-20261201-once"
HOST = "https://paper-api.alpaca.markets"

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PaperReadOnlyBlocked("redirect_forbidden")

def preflight(env, transport):
    if env.get("INTRADAY_PAPER_ORDERS") != "0" or env.get("GRAB_PAPER_STOP_AUTHORIZATION") != "SELL_139_GRAB_STOP_2.65":
        raise PaperReadOnlyBlocked("authorization_missing")
    expected = env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "").strip()
    if not expected:
        raise PaperReadOnlyBlocked("expected_intraday_identity_missing")
    account = fetch_paper_evidence("/v2/account", transport=transport)
    if not isinstance(account, dict) or not account.get("id") or account.get("id") == expected or account.get("account_number") == expected:
        raise PaperReadOnlyBlocked("account_identity_unverified")
    if account.get("status") != "ACTIVE" or account.get("trading_blocked") is not False or account.get("account_blocked") is not False:
        raise PaperReadOnlyBlocked("account_not_active")
    positions = fetch_paper_evidence("/v2/positions", transport=transport)
    if not isinstance(positions, list):
        raise PaperReadOnlyBlocked("positions_invalid")
    grab = [p for p in positions if isinstance(p, dict) and p.get("symbol") == "GRAB"]
    if len(grab) != 1 or Decimal(str(grab[0].get("qty"))) != Decimal(139) or Decimal(str(grab[0].get("qty_available"))) != Decimal(139):
        raise PaperReadOnlyBlocked("grab_quantity_not_exactly_available")
    price = Decimal(str(grab[0].get("current_price")))
    if not price.is_finite() or price <= Decimal("2.65"):
        raise PaperReadOnlyBlocked("stop_not_below_current_price")
    # Fail closed if open order pagination cannot be proven complete.
    open_orders = fetch_paper_evidence("/v2/orders", {"status": "open", "limit": 500, "nested": "true"}, transport)
    if not isinstance(open_orders, list) or len(open_orders) >= 500:
        raise PaperReadOnlyBlocked("open_orders_not_complete")
    for order in open_orders:
        if not isinstance(order, dict):
            raise PaperReadOnlyBlocked("invalid_open_order")
        if order.get("symbol") == "GRAB" and order.get("side") == "sell":
            raise PaperReadOnlyBlocked("existing_grab_sell_order")
        if order.get("client_order_id") == CLIENT_ID:
            raise PaperReadOnlyBlocked("duplicate_client_order_id")
        for leg in order.get("legs") or []:
            if isinstance(leg, dict) and leg.get("symbol") == "GRAB" and leg.get("side") == "sell":
                raise PaperReadOnlyBlocked("existing_grab_sell_leg")
    # Check historical duplicate ID separately, including previously filled/canceled orders.
    history = fetch_paper_evidence("/v2/orders", {"status": "all", "limit": 500, "nested": "true"}, transport)
    if not isinstance(history, list) or len(history) >= 500:
        raise PaperReadOnlyBlocked("order_history_not_complete")
    if any(isinstance(o, dict) and o.get("client_order_id") == CLIENT_ID for o in history):
        raise PaperReadOnlyBlocked("previous_submission_exists")
    return True

def submit(env=None, transport_factory=make_authenticated_paper_transport, sender=None):
    env = os.environ if env is None else env
    key, secret = env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY")
    transport = transport_factory(key, secret)
    preflight(env, transport)
    if sender is None:
        opener = build_opener(HTTPSHandler(context=ssl.create_default_context()), NoRedirect())
        def sender(payload):
            req = Request(HOST + "/v2/orders", data=json.dumps(payload).encode(), method="POST",
                          headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                                   "Content-Type": "application/json", "Accept": "application/json"})
            try:
                with opener.open(req, timeout=10) as response:
                    if response.status not in (200, 201):
                        raise PaperReadOnlyBlocked("unexpected_submission_status")
                    data = response.read(100000)
                    return json.loads(data)
            except HTTPError:
                raise PaperReadOnlyBlocked("broker_rejected_order") from None
            except PaperReadOnlyBlocked:
                raise
            except Exception:
                raise PaperReadOnlyBlocked("submission_status_unknown_check_broker") from None
    payload = {"symbol": "GRAB", "qty": "139", "side": "sell", "type": "stop",
               "stop_price": "2.65", "time_in_force": "gtc",
               "extended_hours": False, "client_order_id": CLIENT_ID}
    response = sender(payload)
    if not isinstance(response, dict) or response.get("client_order_id") != CLIENT_ID or response.get("symbol") != "GRAB":
        raise PaperReadOnlyBlocked("submission_response_unverified_check_broker")
    return response.get("status", "unknown")

if __name__ == "__main__":
    try:
        status = submit()
        print("PAPER GRAB protective stop: broker acknowledged; status:", status)
        print("Check Alpaca PAPER Orders for final state; never rerun blindly.")
    except Exception:
        print("PAPER GRAB stop: BLOCKED or UNKNOWN; inspect PAPER broker orders before retry.")
        sys.exit(1)
