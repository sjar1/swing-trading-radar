"""Injection-only, one-shot protective-order cancel transport for offline tests.

The caller must persist cancel_unknown before the injected broker DELETE.
This is NOT a production executor: only disposable test schema names are
accepted, and no Alpaca client or credential loader is provided.
"""
class CancelTransportBlocked(RuntimeError):
    pass

PAPER="https://paper-api.alpaca.markets"

def cancel_once(*,schema,exit_id,order_id,client_order_id,broker_base,
                account_verified,exclusive_account_verified,
                order_ownership_verified,mark_cancel_unknown,delete):
    if not isinstance(schema,str) or len(schema)!=30 or not schema.startswith("intraday_test_") or any(c not in "0123456789abcdef" for c in schema[14:]):
        raise CancelTransportBlocked("production_schema_disabled")
    if broker_base!=PAPER or account_verified is not True or exclusive_account_verified is not True or order_ownership_verified is not True:
        raise CancelTransportBlocked("paper_account_or_ownership_unverified")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise CancelTransportBlocked("invalid_exit_id")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-"):
        raise CancelTransportBlocked("invalid_client_order_id")
    if not isinstance(order_id,str) or not order_id or len(order_id)>128 or any(c in order_id for c in "/?#"):
        raise CancelTransportBlocked("invalid_broker_order_id")
    if not callable(mark_cancel_unknown) or not callable(delete):
        raise CancelTransportBlocked("missing_durable_or_broker_adapter")
    try:
        persisted=mark_cancel_unknown(schema,exit_id,order_id,client_order_id)
    except Exception as exc:
        raise CancelTransportBlocked("durable_cancel_failed_no_broker_call") from exc
    if persisted is not True:
        raise CancelTransportBlocked("durable_cancel_unconfirmed_no_broker_call")
    # A 204 response only means cancellation was requested; it is NOT proof
    # that the order was canceled. Never retry an ambiguous DELETE.
    try:
        response=delete("/v2/orders/"+order_id)
    except Exception as exc:
        raise CancelTransportBlocked("cancel_ambiguous_never_retry_reconcile") from exc
    if response is not None and response!=204:
        raise CancelTransportBlocked("cancel_response_ambiguous_never_retry_reconcile")
    return {"status":"CANCEL_REQUESTED_NOT_CONFIRMED","order_id":order_id,
            "durable_state":"cancel_unknown","retry_cancel":False,
            "cancel_confirmed":False,"flat_verified":False,
            "execution_enabled":False}
