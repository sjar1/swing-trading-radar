"""Read-only PAPER durable-intent to broker-order reconciliation.

A single exact broker lookup can confirm an observed order's identity, but
cannot establish account history completeness or authorize submission.
"""
from urllib.parse import quote
class DurableEvidenceBlocked(RuntimeError):pass
PAPER="https://paper-api.alpaca.markets"
STATUSES={"pending_new","new","accepted","partially_filled","filled",
          "canceled","rejected","expired","pending_cancel","pending_replace",
          "done_for_day","stopped","suspended","calculated","replaced"}
DURABLE={"unknown","submitted","accepted","partially_filled","filled",
         "canceled","rejected","expired"}

def inspect(*,get,broker_base,account_verified,client_order_id,
            durable_state,durable_broker_id):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise DurableEvidenceBlocked("paper_account_not_verified")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in client_order_id):
        raise DurableEvidenceBlocked("invalid_client_order_id")
    if durable_state not in DURABLE:
        raise DurableEvidenceBlocked("invalid_durable_state")
    if durable_broker_id is not None and (not isinstance(durable_broker_id,str) or not durable_broker_id):
        raise DurableEvidenceBlocked("invalid_durable_broker_id")
    path="/v2/orders:by_client_order_id?client_order_id="+quote(client_order_id,safe="")
    try:order=get(path)
    except Exception as exc:
        raise DurableEvidenceBlocked("broker_lookup_ambiguous_no_retry") from exc
    if not isinstance(order,dict) or order.get("client_order_id")!=client_order_id or not isinstance(order.get("id"),str) or not order["id"]:
        raise DurableEvidenceBlocked("broker_identity_unverified")
    if order.get("status") not in STATUSES:
        raise DurableEvidenceBlocked("unknown_broker_status")
    if durable_broker_id is not None and order["id"]!=durable_broker_id:
        raise DurableEvidenceBlocked("durable_broker_id_mismatch")
    if durable_state in {"submitted","accepted","partially_filled","filled","canceled","rejected","expired"} and durable_broker_id is None:
        raise DurableEvidenceBlocked("persisted_broker_id_missing")
    # Never infer terminality of a bracket's protective children from parent
    # status; a fill may have opened exposure requiring further reconciliation.
    return {"status":"READ_ONLY_ORDER_IDENTITY_OBSERVED",
            "client_order_id":client_order_id,"broker_order_id":order["id"],
            "broker_status":order["status"],
            "durable_state":durable_state,
            "durable_id_consistent":durable_broker_id is not None,
            "manual_reconciliation_required":True,
            "account_history_complete":False,
            "position_attribution_certified":False,
            "protective_exit_verified":False,
            "retry_submission":False,"retry_close":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
