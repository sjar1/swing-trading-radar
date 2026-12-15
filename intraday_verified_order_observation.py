"""Read-only verification of an Alpaca PAPER order before durable reconciliation.

This is NOT an execution authorization or broker-write adapter. It binds the
transport receipt to a separately fetched broker order and exact intent ID.
"""
from intraday_durable_broker_ack import validate
from intraday_durable_fill_reconciliation import DurableFillBlocked

class ObservationBlocked(RuntimeError):
    pass

def verify(*,client_order_id,transport_ack,broker_order,account_verified,
           broker_base="https://paper-api.alpaca.markets"):
    if not isinstance(transport_ack,dict) or transport_ack.get("client_order_id")!=client_order_id:
        raise ObservationBlocked("transport_receipt_identity_mismatch")
    expected_id=transport_ack.get("broker_order_id")
    if not isinstance(expected_id,str) or not expected_id:
        raise ObservationBlocked("missing_transport_broker_id")
    try:
        observed_id,status=validate(client_order_id=client_order_id,
            broker_order=broker_order,account_verified=account_verified,
            broker_base=broker_base)
    except DurableFillBlocked as exc:
        raise ObservationBlocked("broker_observation_unverified") from exc
    if observed_id!=expected_id:
        raise ObservationBlocked("transport_broker_id_mismatch")
    if broker_order.get("order_class")!="bracket" or broker_order.get("type")!="limit":
        raise ObservationBlocked("unexpected_broker_order_type")
    if broker_order.get("time_in_force")!="day" or broker_order.get("qty") not in ("1",1):
        raise ObservationBlocked("unexpected_broker_order_size")
    if broker_order.get("symbol") not in {"SPY","QQQ","AAPL","MSFT","NVDA","AMD"}:
        raise ObservationBlocked("unexpected_broker_symbol")
    return {"client_order_id":client_order_id,"broker_order_id":observed_id,
            "broker_status":status,"observation_verified":True,
            "broker_writes":0,"execution_enabled":False,"retry_submission":False}
