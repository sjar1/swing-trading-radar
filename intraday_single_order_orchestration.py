"""Isolated single-order PAPER transport orchestration for offline testing only.

Requires a durable attempt callback and explicit verified exit capability.
No workflow imports or invokes this function; no real Alpaca transport provided.
"""
from intraday_single_order_transport import submit_once,TransportBlocked,PAPER

class PilotOrchestrationBlocked(RuntimeError):
    pass

def execute_test_once(*,payload,mark_attempt_unknown,post,
                      account_isolated,flatten_executor_verified,
                      authorization,broker_base=PAPER):
    if broker_base!=PAPER or account_isolated is not True or flatten_executor_verified is not True or authorization!="SINGLE_PAPER_ORDER":
        raise PilotOrchestrationBlocked("execution_preconditions_not_proven")
    if not callable(mark_attempt_unknown) or not callable(post):
        raise PilotOrchestrationBlocked("missing_durable_or_broker_adapter")
    # Validate before changing durable state, so invalid payloads cannot create
    # an ambiguous reservation.
    from intraday_single_order_transport import validate_order
    validate_order(payload)
    try:
        persisted=mark_attempt_unknown(payload["client_order_id"])
    except Exception as exc:
        raise PilotOrchestrationBlocked("durable_attempt_failed_no_broker_call") from exc
    if persisted is not True:
        raise PilotOrchestrationBlocked("durable_attempt_unconfirmed_no_broker_call")
    # Any broker transport or acknowledgement ambiguity is terminal for this
    # invocation. Never retry the POST; reconcile using client_order_id.
    return submit_once(payload=payload,base=broker_base,account_isolated=True,
                       attempt_persisted=True,flatten_executor_verified=True,
                       authorization=authorization,post=post)
