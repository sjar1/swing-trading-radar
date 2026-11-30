"""One-shot PAPER broker transport with explicit durable-before-network contract.

This is a component, NOT an enabled executor. No workflow calls submit_once.
Caller must durably record the attempt, prove account separation and flatten
readiness, and supply a single-use authorization. Any ambiguity fails closed.
"""
from urllib.parse import urlparse

class TransportBlocked(RuntimeError):
    pass

PAPER="https://paper-api.alpaca.markets"

def validate_order(payload):
    if not isinstance(payload,dict):
        raise TransportBlocked("invalid_payload")
    required={"symbol","qty","side","type","time_in_force","limit_price",
              "order_class","take_profit","stop_loss","client_order_id"}
    if not required.issubset(payload) or payload.get("side")!="buy" or payload.get("type")!="limit" or payload.get("time_in_force")!="day" or payload.get("order_class")!="bracket":
        raise TransportBlocked("not_a_bounded_bracket_order")
    if payload.get("symbol") not in {"SPY","QQQ","AAPL","MSFT","NVDA","AMD"}:
        raise TransportBlocked("symbol_not_allowed")
    if payload.get("qty") not in ("1",1) or isinstance(payload.get("qty"),bool):
        raise TransportBlocked("pilot_quantity_must_be_one")
    from decimal import Decimal, InvalidOperation
    try:
        entry=Decimal(str(payload["limit_price"]))
        stop=Decimal(str(payload["stop_loss"]["stop_price"]))
        target=Decimal(str(payload["take_profit"]["limit_price"]))
    except (InvalidOperation,KeyError,TypeError,ValueError) as exc:
        raise TransportBlocked("invalid_prices") from exc
    if not all(x.is_finite() for x in (entry,stop,target)) or not 0<stop<entry<target or entry>250 or entry-stop>25 or target-entry<3*(entry-stop):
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
