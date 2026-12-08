"""Read-only PAPER intent recovery decision gate.

This module never POSTs, cancels, closes, or transitions durable state.
It makes unknown submissions visible and prohibits replaying a broker POST.
"""
from intraday_durable_ack import next_action,TransitionBlocked

class RecoveryBlocked(RuntimeError):
    pass

VALID_STATES={"reserved","unknown","submitted","accepted","partially_filled",
              "filled","canceled","rejected","expired","closed"}

def decide_recovery(*,client_order_id,durable_state,durable_broker_id,
                    broker_orders,account_verified,history_complete):
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-"):
        raise RecoveryBlocked("invalid_client_order_id")
    if durable_state not in VALID_STATES:
        raise RecoveryBlocked("invalid_durable_state")
    if durable_broker_id is not None and (not isinstance(durable_broker_id,str) or not durable_broker_id):
        raise RecoveryBlocked("invalid_durable_broker_id")
    if account_verified is not True or history_complete is not True:
        raise RecoveryBlocked("incomplete_broker_evidence")
    if not isinstance(broker_orders,list):
        raise RecoveryBlocked("invalid_broker_orders")
    matches=[]
    seen=set()
    for order in broker_orders:
        if not isinstance(order,dict) or not isinstance(order.get("id"),str) or not order["id"] or not isinstance(order.get("client_order_id"),str):
            raise RecoveryBlocked("invalid_broker_order")
        if order["id"] in seen:
            raise RecoveryBlocked("duplicate_broker_order")
        seen.add(order["id"])
        if order["client_order_id"]==client_order_id:
            matches.append(order)
    if len(matches)>1:
        raise RecoveryBlocked("duplicate_client_order_id")
    observed=matches[0] if matches else None
    if observed is not None and durable_broker_id and observed["id"]!=durable_broker_id:
        raise RecoveryBlocked("broker_order_identity_mismatch")
    if durable_state in {"submitted","accepted","partially_filled","filled","closed"} and observed is None:
        raise RecoveryBlocked("persisted_order_missing_from_history")
    if durable_state=="reserved" and observed is not None:
        raise RecoveryBlocked("unsubmitted_intent_has_broker_order")
    if durable_state in {"canceled","rejected","expired"} and observed is None and durable_broker_id:
        raise RecoveryBlocked("terminal_order_missing_from_history")
    if observed is not None and observed.get("status") not in {
        "new","accepted","pending_new","partially_filled","filled",
        "canceled","rejected","expired","pending_cancel","pending_replace",
        "done_for_day","stopped","suspended","calculated","replaced"}:
        raise RecoveryBlocked("unknown_broker_status")
    action=next_action(durable_state,durable_broker_id)
    return {"status":"READ_ONLY_RECOVERY_REVIEW","durable_state":durable_state,
            "broker_order_observed":observed is not None,
            "suggested_action":action,"manual_review_required":durable_state=="unknown",
            "retry_submission":False,"execution_enabled":False,
            "broker_writes":0,"database_writes":0,
            "account_isolated_certified":False,"flatten_executor_verified":False}
