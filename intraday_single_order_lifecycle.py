"""Single-order PAPER lifecycle coordinator; dependency-injected, no live runner.

The coordinator requires a durable state transition BEFORE the broker POST,
never retries uncertain submissions, and requires independently certified
flattening. This module does not enable scheduled or manual broker execution.
"""
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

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


def validate_supervised_entry_quote(payload, preflight, now):
    """Validate the entry terms against a fresh quote and available buying power."""
    observed = preflight.get("quote_timestamp")
    if (not isinstance(payload, dict) or preflight.get("quote_symbol") != payload.get("symbol")
            or not isinstance(observed, datetime) or observed.utcoffset() is None
            or not timedelta(0) <= now - observed <= timedelta(seconds=30)):
        raise LifecycleBlocked("fresh_pilot_quote_required")
    try:
        validate_order(payload)
        ask = Decimal(str(preflight.get("quote_ask")))
        limit = Decimal(str(payload["limit_price"]))
        buying_power = Decimal(str(preflight.get("buying_power")))
    except (TransportBlocked, InvalidOperation, TypeError, ValueError) as exc:
        raise LifecycleBlocked("invalid_supervised_pilot_order") from exc
    if (not ask.is_finite() or not buying_power.is_finite()
            or not 0 < ask <= limit <= buying_power):
        raise LifecycleBlocked("approved_limit_or_buying_power_no_longer_valid")


def run_supervised_entry(*, payload, approval, preflight, now, ledger, broker):
    """Connect verified, single-order approval evidence to Bot 2's adapters.

    The caller must authenticate approval and gather fresh account and quote
    evidence. This function has no workflow trigger or credentials of its own.
    """
    if not isinstance(now, datetime) or now.utcoffset() is None:
        raise LifecycleBlocked("invalid_pilot_clock")
    if (not isinstance(approval, dict) or approval.get("environment") != "PAPER"
            or approval.get("payload") != payload
            or not isinstance(approval.get("account_id"), str) or not approval["account_id"].strip()
            or not isinstance(approval.get("expires_at"), datetime)
            or approval["expires_at"].utcoffset() is None
            or not now < approval["expires_at"] <= now + timedelta(minutes=15)):
        raise LifecycleBlocked("exact_unexpired_paper_approval_required")

    exit_ready = isinstance(preflight, dict) and (
        preflight.get("flatten_executor_verified") is True
        or (preflight.get("manual_first_pilot_backstop") is True
            and approval.get("manual_first_pilot_backstop") is True)
    )
    if (not isinstance(preflight, dict) or preflight.get("account_id") != approval["account_id"]
            or preflight.get("paper_account_distinct_and_bound") is not True
            or preflight.get("entry_window_open") is not True
            or preflight.get("blocked_session_verified") is not True
            or preflight.get("broker_trading_blocked") is not False
            or not exit_ready
            or any(type(preflight.get(field)) is not int or preflight[field] != 0
                   for field in ("open_positions", "open_orders", "unresolved_intents", "exit_claims"))):
        raise LifecycleBlocked("supervised_paper_preflight_blocked")

    validate_supervised_entry_quote(payload, preflight, now)

    verify_supervised_account(broker, approval["account_id"])
    try:
        reserved = ledger.reserve_entry(payload)
    except Exception as exc:
        raise LifecycleBlocked("entry_reservation_uncertain_no_broker_write") from exc
    if reserved is not True:
        raise LifecycleBlocked("entry_already_reserved_or_session_blocked")

    return execute_one(
        payload=payload, account_isolated=True, flatten_executor_verified=exit_ready,
        session_authorized=True, read_intent=ledger.read_intent,
        mark_unknown=ledger.mark_unknown, record_ack=ledger.record_ack, post=broker.post_entry,
    )


def run_supervised_exit(*, entry_client_order_id, action, approval, account_id,
                        now, read_exit_plan, ledger, broker):
    """Apply one exact, short-lived PAPER exit approval to the bound entry."""
    if (not isinstance(now, datetime) or now.utcoffset() is None
            or not isinstance(account_id, str) or not account_id.strip()
            or not isinstance(entry_client_order_id, str)
            or not entry_client_order_id.startswith("intraday-pilot-")
            or not isinstance(action, dict) or not isinstance(approval, dict)
            or approval.get("environment") != "PAPER"
            or approval.get("account_id") != account_id
            or approval.get("entry_client_order_id") != entry_client_order_id
            or approval.get("action") != action):
        raise LifecycleBlocked("exact_bound_paper_exit_approval_required")
    expires = approval.get("expires_at")
    if (not isinstance(expires, datetime) or expires.utcoffset() is None
            or not now < expires <= now + timedelta(minutes=15)):
        raise LifecycleBlocked("exact_bound_paper_exit_approval_required")

    if action.get("kind") == "close_position":
        order = action.get("order")
        expected_client = entry_client_order_id.replace("intraday-pilot-", "intraday-exit-", 1)
        if not isinstance(order, dict) or order.get("client_order_id") != expected_client:
            raise LifecycleBlocked("supervised_exit_client_id_mismatch")

    verify_supervised_account(broker, account_id)

    return execute_exit_step(
        approved_action=action, read_exit_plan=lambda: read_exit_plan(entry_client_order_id),
        claim_once=lambda approved: ledger.claim_exit_once(entry_client_order_id, approved),
        cancel_order=broker.cancel_order, submit_exit=broker.submit_exit,
    )


def verify_supervised_account(broker, expected_account):
    account = broker.get("/v2/account")
    if (not isinstance(expected_account, str) or not expected_account.strip()
            or not isinstance(account, dict) or account.get("id") != expected_account
            or account.get("status") != "ACTIVE"
            or account.get("trading_blocked") is not False
            or account.get("account_blocked") is not False):
        raise LifecycleBlocked("supervised_paper_account_unverified")


def reconcile_supervised_entry(*, payload, account_id, ledger, broker):
    """Observe a previous attempt and repair the ledger without submitting."""
    from urllib.parse import urlencode

    validate_order(payload)
    verify_supervised_account(broker, account_id)
    client = payload["client_order_id"]
    state, recorded_id = ledger.read_intent(client)
    if state not in {"unknown", "submitted", "accepted", "partially_filled", "filled",
                     "canceled", "rejected", "expired"}:
        raise LifecycleBlocked("entry_has_no_durable_broker_attempt")
    query = urlencode({"client_order_id": client, "nested": "true"})
    order = broker.get("/v2/orders:by_client_order_id?" + query)
    if not isinstance(order, dict):
        raise LifecycleBlocked("broker_entry_does_not_match_approval")
    broker_id = order.get("id")
    status = order.get("status")
    try:
        matches = (
            isinstance(broker_id, str) and bool(broker_id)
            and (recorded_id == broker_id or (state == "unknown" and recorded_id is None))
            and order.get("client_order_id") == client
            and all(order.get(key) == payload[key] for key in (
                "symbol", "side", "type", "order_class", "time_in_force",
            ))
            and Decimal(str(order.get("qty"))) == 1
            and Decimal(str(order.get("limit_price"))) == Decimal(str(payload["limit_price"]))
        )
    except (InvalidOperation, TypeError, ValueError):
        matches = False
    if not matches:
        raise LifecycleBlocked("broker_entry_does_not_match_approval")
    if status == "filled":
        legs = order.get("legs")
        try:
            expected = {
                ("limit", Decimal(str(payload["take_profit"]["limit_price"]))),
                ("stop", Decimal(str(payload["stop_loss"]["stop_price"]))),
            }
            observed = {
                (leg["type"], Decimal(str(leg["limit_price"] if leg["type"] == "limit"
                                          else leg["stop_price"])))
                for leg in legs if leg["symbol"] == payload["symbol"] and leg["side"] == "sell"
                and Decimal(str(leg["qty"])) == 1
            }
            fill_verified = len(legs) == 2 and expected == observed and Decimal(str(order["filled_qty"])) == 1
        except (AttributeError, InvalidOperation, KeyError, TypeError, ValueError):
            fill_verified = False
        if not fill_verified:
            raise LifecycleBlocked("broker_entry_fill_or_linked_exits_unverified")

    if state == "unknown":
        if ledger.record_ack(client, {"client_order_id": client, "broker_order_id": broker_id}) is not True:
            raise LifecycleBlocked("broker_ack_not_persisted_reconcile_no_retry")
    elif status == "filled" and state in {"submitted", "accepted", "partially_filled"}:
        if ledger.reconcile_filled_entry(client, broker_id) is not True:
            raise LifecycleBlocked("broker_fill_not_persisted_reconcile_no_retry")

    final_state, final_id = ledger.read_intent(client)
    if final_id != broker_id or (status == "filled" and final_state != "filled"):
        raise LifecycleBlocked("broker_ledger_state_requires_reconciliation")
    return {"broker_status": status, "ledger_state": final_state,
            "filled_entry_and_linked_exit_terms_verified": status == "filled",
            "retry_submission": False}
