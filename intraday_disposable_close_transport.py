"""Disposable-schema-only, one-shot PAPER position-close transport.

Offline injection seam, not a production executor. Requires a durable
close_unknown transition before an injected PAPER order POST. A broker
acknowledgement is NOT evidence of a fill or a flat position. No retries.
"""
from decimal import Decimal,InvalidOperation

PAPER="https://paper-api.alpaca.markets"
class CloseTransportBlocked(RuntimeError):
    pass

def close_once(*,schema,exit_id,client_order_id,symbol,position_qty,
               broker_base,account_verified,exclusive_account_verified,
               position_ownership_verified,protective_orders_terminal_verified,
               open_order_ids,mark_close_unknown,post):
    if not isinstance(schema,str) or len(schema)!=30 or not schema.startswith("intraday_test_") or any(c not in "0123456789abcdef" for c in schema[14:]):
        raise CloseTransportBlocked("production_schema_disabled")
    if broker_base!=PAPER or account_verified is not True or exclusive_account_verified is not True:
        raise CloseTransportBlocked("paper_account_unverified")
    if position_ownership_verified is not True or protective_orders_terminal_verified is not True:
        raise CloseTransportBlocked("position_or_protective_orders_unverified")
    if open_order_ids!=[]:
        raise CloseTransportBlocked("open_orders_not_proven_absent")
    if not isinstance(exit_id,str) or not exit_id.startswith("intraday-") or len(exit_id)>128:
        raise CloseTransportBlocked("invalid_exit_id")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128:
        raise CloseTransportBlocked("invalid_client_order_id")
    if symbol not in {"SPY","QQQ","AAPL","MSFT","NVDA","AMD"}:
        raise CloseTransportBlocked("symbol_not_allowed")
    try:
        quantity=Decimal(str(position_qty))
    except (InvalidOperation,ValueError,TypeError) as exc:
        raise CloseTransportBlocked("invalid_quantity") from exc
    if isinstance(position_qty,bool) or not quantity.is_finite() or quantity!=Decimal("1"):
        raise CloseTransportBlocked("pilot_requires_exactly_one_owned_share")
    if not callable(mark_close_unknown) or not callable(post):
        raise CloseTransportBlocked("missing_durable_or_broker_adapter")
    payload={"symbol":symbol,"qty":"1","side":"sell","type":"market",
             "time_in_force":"day","client_order_id":client_order_id}
    try:
        persisted=mark_close_unknown(schema,exit_id,client_order_id)
    except Exception as exc:
        raise CloseTransportBlocked("durable_close_failed_no_broker_call") from exc
    if persisted is not True:
        raise CloseTransportBlocked("durable_close_unconfirmed_no_broker_call")
    try:
        acknowledgement=post("/v2/orders",payload)
    except Exception as exc:
        raise CloseTransportBlocked("close_ambiguous_never_retry_reconcile") from exc
    if not isinstance(acknowledgement,dict) or acknowledgement.get("client_order_id")!=client_order_id or not isinstance(acknowledgement.get("id"),str) or not acknowledgement["id"]:
        raise CloseTransportBlocked("close_ack_ambiguous_never_retry_reconcile")
    return {"status":"CLOSE_ACKNOWLEDGED_NOT_FILLED",
            "broker_order_id":acknowledgement["id"],"client_order_id":client_order_id,
            "durable_state":"close_unknown","retry_close":False,
            "flat_verified":False,"execution_enabled":False}
