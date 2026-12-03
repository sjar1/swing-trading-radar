"""Single-order PAPER lifecycle coordinator; dependency-injected, no live runner.

The coordinator requires a durable state transition BEFORE the broker POST,
never retries uncertain submissions, and requires independently certified
flattening. This module does not enable scheduled or manual broker execution.
"""
from intraday_single_order_transport import submit_once, validate_order, TransportBlocked, PAPER
from intraday_durable_ack import next_action

class LifecycleBlocked(RuntimeError):
    pass

def execute_one(*,payload,account_isolated,flatten_executor_verified,
                session_authorized,read_intent,mark_unknown,record_ack,post):
    """Injected functions must provide transactional durability and PAPER transport.

    read_intent(id)->(state,broker_id), mark_unknown(id)->committed bool,
    record_ack(id,broker_ack)->committed bool. The attempt is irrevocably
    marked UNKNOWN before network access; any uncertainty requires reconciliation.
    """
    if account_isolated is not True or flatten_executor_verified is not True or session_authorized is not True:
        raise LifecycleBlocked("execution_preconditions_not_certified")
    if not all(callable(fn) for fn in (read_intent,mark_unknown,record_ack,post)):
        raise LifecycleBlocked("missing_durable_or_broker_adapter")
    if not isinstance(payload,dict) or not isinstance(payload.get("client_order_id"),str):
        raise LifecycleBlocked("invalid_client_id")
    client=payload["client_order_id"]
    state=read_intent(client)
    if not isinstance(state,(tuple,list)) or len(state)!=2 or state[0]!="reserved" or state[1] is not None:
        raise LifecycleBlocked("intent_not_fresh_or_submission_ambiguous")
    try:
        validate_order(payload)
    except TransportBlocked as exc:
        raise LifecycleBlocked("invalid_pilot_order_no_submission") from exc
    # The callback must be an atomic CAS reserved->unknown and commit before POST.
    try:
        committed=mark_unknown(client)
    except Exception as exc:
        raise LifecycleBlocked("durable_attempt_commit_uncertain_no_submission") from exc
    if committed is not True:
        raise LifecycleBlocked("durable_attempt_not_committed_no_submission")
    # Broker may have received the POST even if the response is lost: no retry.
    try:
        ack=submit_once(payload=payload,base=PAPER,account_isolated=True,
            attempt_persisted=True,flatten_executor_verified=True,
            authorization="SINGLE_PAPER_ORDER",post=post)
    except TransportBlocked as exc:
        raise LifecycleBlocked("submission_ambiguous_reconcile_by_client_id_never_retry") from exc
    try:
        persisted=record_ack(client,ack)
    except Exception as exc:
        raise LifecycleBlocked("broker_ack_persistence_uncertain_reconcile_no_retry") from exc
    if persisted is not True:
        raise LifecycleBlocked("broker_ack_not_persisted_reconcile_no_retry")
    return {"client_order_id":client,"broker_order_id":ack["broker_order_id"],
            "ack_durable":True,"retry_submission":False,"automatic_trading_enabled":False}

def recovery_action(state,broker_id):
    return next_action(state,broker_id)


def execute_exit_step(*, approved_action, read_exit_plan, claim_once,
                      cancel_order, submit_exit):
    """Run one explicitly approved PAPER exit action through injected callbacks.

    Approval must describe the exact action. The claim must be durably committed
    and unique across runs. A later observation reconciles every broker response.
    """
    if not isinstance(approved_action, dict) or not all(callable(callback) for callback in
            (read_exit_plan, claim_once, cancel_order, submit_exit)):
        raise LifecycleBlocked("missing_exit_approval_or_adapter")
    if approved_action.get("environment") != "PAPER":
        raise LifecycleBlocked("paper_exit_approval_required")

    plan = read_exit_plan()
    if not isinstance(plan, dict):
        raise LifecycleBlocked("exit_plan_unavailable")
    kind = approved_action.get("kind")
    if kind == "cancel_protection":
        order_id = approved_action.get("order_id")
        if (not isinstance(order_id, str) or not order_id
                or plan.get("reason") != "protective_cancellation_required"
                or not isinstance(plan.get("cancel_order_ids"), list)
                or order_id not in plan["cancel_order_ids"]):
            raise LifecycleBlocked("approved_cancellation_does_not_match_fresh_plan")
        send, argument = cancel_order, order_id
    elif kind == "close_position":
        order = approved_action.get("order")
        if not isinstance(order, dict):
            raise LifecycleBlocked("approved_exit_does_not_match_fresh_plan")
        client = order.get("client_order_id")
        expected = plan.get("close")
        if (plan.get("reason") != "verified_position_ready_for_exit_review" or not expected
                or not isinstance(client, str) or not client.startswith("intraday-exit-")
                or order != {**expected, "type": "market", "time_in_force": "day",
                             "client_order_id": client}):
            raise LifecycleBlocked("approved_exit_does_not_match_fresh_plan")
        send, argument = submit_exit, order.copy()
    else:
        raise LifecycleBlocked("unsupported_exit_action")

    try:
        committed = claim_once(approved_action)
    except Exception as exc:
        raise LifecycleBlocked("durable_exit_claim_uncertain_no_broker_write") from exc
    if committed is not True:
        raise LifecycleBlocked("durable_exit_claim_missing_no_broker_write")
    try:
        send(argument)
    except Exception as exc:
        raise LifecycleBlocked("exit_broker_response_uncertain_reconcile_no_retry") from exc
    return {"reconciliation_required": True, "retry_allowed": False,
            "automatic_trading_enabled": False}
