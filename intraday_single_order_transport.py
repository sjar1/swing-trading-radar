"""One-shot PAPER broker transport with explicit durable-before-network contract.

This is a component, NOT an enabled executor. No workflow calls submit_once.
Caller must durably record the attempt, prove account separation and flatten
readiness, and supply a single-use authorization. Any ambiguity fails closed.
"""
from decimal import Decimal, InvalidOperation
import http.client
import json
import re
from urllib.parse import urlencode, urlsplit
from uuid import UUID

class TransportBlocked(RuntimeError):
    pass

PAPER="https://paper-api.alpaca.markets"
SMALL_MID_CAP_PILOT_SESSION = "2026-12-08"
SMALL_MID_CAP_PILOT_SYMBOLS = ("BOX", "CHWY", "GTLB", "HIMS", "PUBM", "SHAK", "UPST")
MIN_PILOT_REWARD_RISK = Decimal("1.5")

def validate_order(payload):
    if not isinstance(payload,dict):
        raise TransportBlocked("invalid_payload")
    required={"symbol","qty","side","type","time_in_force","limit_price",
              "order_class","take_profit","stop_loss","client_order_id"}
    if not required.issubset(payload) or payload.get("side")!="buy" or payload.get("type")!="limit" or payload.get("time_in_force")!="day" or payload.get("order_class")!="bracket":
        raise TransportBlocked("not_a_bounded_bracket_order")
    if payload.get("symbol") not in SMALL_MID_CAP_PILOT_SYMBOLS:
        raise TransportBlocked("symbol_not_allowed")
    if payload.get("qty") not in ("1",1) or isinstance(payload.get("qty"),bool):
        raise TransportBlocked("pilot_quantity_must_be_one")
    try:
        entry=Decimal(str(payload["limit_price"]))
        stop=Decimal(str(payload["stop_loss"]["stop_price"]))
        target=Decimal(str(payload["take_profit"]["limit_price"]))
    except (InvalidOperation,KeyError,TypeError,ValueError) as exc:
        raise TransportBlocked("invalid_prices") from exc
    if not all(x.is_finite() for x in (entry,stop,target)) or not 0<stop<entry<target or entry>250 or entry-stop>25 or target-entry<MIN_PILOT_REWARD_RISK*(entry-stop):
        raise TransportBlocked("pilot_risk_or_reward_limit")
    if not isinstance(payload["client_order_id"],str) or not payload["client_order_id"].startswith("intraday-"):
        raise TransportBlocked("invalid_client_order_id")
    return True

def submit_once(*,payload,base,account_isolated,attempt_persisted,
                flatten_executor_verified,authorization,post):
    """Injection-only primitive; NEVER automatically retry on transport failure.

    No production code currently provides a verified flatten executor, so this
    component cannot be reached from a GitHub Actions trading workflow.
    """
    if base!=PAPER or account_isolated is not True or attempt_persisted is not True or flatten_executor_verified is not True or authorization!="SINGLE_PAPER_ORDER":
        raise TransportBlocked("execution_preconditions_not_proven")
    validate_order(payload)
    if not callable(post):
        raise TransportBlocked("invalid_transport")
    try:
        ack=post("/v2/orders",payload)
    except Exception as exc:
        raise TransportBlocked("submission_ambiguous_reconcile_by_client_id_never_retry") from exc
    if not isinstance(ack,dict) or ack.get("client_order_id")!=payload["client_order_id"] or not isinstance(ack.get("id"),str) or not ack["id"]:
        raise TransportBlocked("acknowledgement_ambiguous_reconcile_by_client_id_never_retry")
    return {"broker_order_id":ack["id"],"client_order_id":payload["client_order_id"],
            "acknowledged":True,"retry_submission":False}


class PaperPilotBroker:
    """PAPER-only HTTP callbacks for the separately authorized pilot lifecycle."""

    def __init__(self, *, key, secret, bound_account, allow_writes=False,
                 connection_factory=http.client.HTTPSConnection):
        if not all(isinstance(value, str) and value.strip()
                   for value in (key, secret, bound_account)):
            raise TransportBlocked("missing_paper_credentials_or_binding")
        self._headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
        self._bound_account = bound_account
        self._allow_writes = allow_writes is True
        self._connect = connection_factory

    def _request(self, method, path, statuses, payload=None):
        headers = dict(self._headers)
        body = None
        if payload is not None:
            body = json.dumps(payload, allow_nan=False)
            headers["Content-Type"] = "application/json"
        connection = self._connect("paper-api.alpaca.markets", timeout=15)
        try:
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            if response.status not in statuses:
                raise TransportBlocked(f"paper_http_{response.status}")
            return None if response.status == 204 else json.loads(response.read())
        finally:
            connection.close()

    def get(self, path):
        if not isinstance(path, str) or not path.startswith("/v2/") or urlsplit(path).fragment:
            raise TransportBlocked("invalid_paper_get_path")
        return self._request("GET", path, (200,))

    def get_order(self, client_order_id):
        query = urlencode({"client_order_id": client_order_id})
        return self.get("/v2/orders:by_client_order_id?" + query)

    def _verify_write(self):
        if not self._allow_writes:
            raise TransportBlocked("paper_writes_disabled")
        account = self.get("/v2/account")
        if (not isinstance(account, dict) or account.get("id") != self._bound_account
                or account.get("status") != "ACTIVE" or account.get("trading_blocked") is not False
                or account.get("account_blocked") is not False):
            raise TransportBlocked("paper_write_account_unverified")

    def post_entry(self, path, payload):
        if path != "/v2/orders":
            raise TransportBlocked("invalid_paper_entry_path")
        validate_order(payload)
        self._verify_write()
        return self._request("POST", "/v2/orders", (200, 201), payload)

    def cancel_order(self, order_id):
        try:
            broker_id = UUID(order_id)
        except (ValueError, TypeError, AttributeError):
            raise TransportBlocked("invalid_paper_order_id") from None
        self._verify_write()
        return self._request("DELETE", f"/v2/orders/{broker_id}", (204,))

    def submit_exit(self, order):
        if not isinstance(order, dict) or set(order) != {
            "symbol", "qty", "side", "type", "time_in_force", "client_order_id",
        }:
            raise TransportBlocked("invalid_paper_exit_order")
        symbol, client = order["symbol"], order["client_order_id"]
        if (order["qty"] != "1" or order["side"] != "sell" or order["type"] != "market"
                or order["time_in_force"] != "day" or not isinstance(symbol, str)
                or not re.fullmatch(r"[A-Z]{1,8}", symbol) or not isinstance(client, str)
                or not re.fullmatch(r"intraday-exit-[A-Za-z0-9-]{1,35}", client)):
            raise TransportBlocked("invalid_paper_exit_order")
        self._verify_write()
        ack = self._request("POST", "/v2/orders", (200, 201), order)
        if (not isinstance(ack, dict) or ack.get("client_order_id") != client
                or not isinstance(ack.get("id"), str) or not ack["id"]):
            raise TransportBlocked("paper_exit_acknowledgment_unverified")
        return ack
