"""Read-only Alpaca PAPER exit observation adapter.

Broker GET is dependency injected. No cancel/close endpoints, POST, DELETE,
or production workflow. Never interprets a request receipt as completion.
"""
from intraday_protective_exit_protocol import decide

PAPER="https://paper-api.alpaca.markets"
class ExitObservationBlocked(RuntimeError):
    pass

def observe(*,get,account_verified,broker_base,phase,position_qty,
            owned_order_ids,cancel_confirmed=False,close_confirmed=False):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise ExitObservationBlocked("paper_account_or_reader_not_verified")
    try:
        orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
    except Exception as exc:
        raise ExitObservationBlocked("broker_read_failed_no_retry") from exc
    if not isinstance(orders,list) or not isinstance(positions,list):
        raise ExitObservationBlocked("incomplete_broker_snapshot")
    if len(orders)>=500:
        raise ExitObservationBlocked("open_orders_pagination_unverified")
    if any(not isinstance(o,dict) or not isinstance(o.get("id"),str) or not o["id"] for o in orders):
        raise ExitObservationBlocked("invalid_broker_order")
    if any(not isinstance(p,dict) or not isinstance(p.get("symbol"),str) for p in positions):
        raise ExitObservationBlocked("invalid_broker_position")
    # Broker position quantity is observed separately from the caller's
    # attributed position; disagreement must stop any planned action.
    from decimal import Decimal,InvalidOperation
    try:
        observed=sum((Decimal(str(p["qty"])) for p in positions),Decimal("0"))
        attributed=Decimal(str(position_qty))
    except (KeyError,InvalidOperation,TypeError,ValueError) as exc:
        raise ExitObservationBlocked("invalid_position_quantity") from exc
    if observed!=attributed or observed<0 or not observed.is_finite():
        raise ExitObservationBlocked("broker_position_attribution_mismatch")
    result=decide(phase=phase,position_qty=str(attributed),
        open_order_ids=[o["id"] for o in orders],
        owned_order_ids=owned_order_ids,cancel_confirmed=cancel_confirmed,
        close_confirmed=close_confirmed,broker_snapshot_complete=True,
        account_verified=True)
    return {**result,"source":"paper_read_only_snapshot","broker_writes":0,
            "execution_enabled":False}
