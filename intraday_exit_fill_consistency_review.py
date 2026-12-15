"""Independent read-only exit fill and terminal order consistency review.

This is a bounded snapshot consistency check, not complete account-history
certification, account exclusivity, ownership proof, or a flatten authorization.
"""
from decimal import Decimal,InvalidOperation
from intraday_exit_order_evidence import verify_terminal_orders,ExitOrderEvidenceBlocked
from intraday_exit_snapshot_guard import verify as verify_snapshot,SnapshotBlocked
PAPER="https://paper-api.alpaca.markets"
class ExitFillConsistencyBlocked(RuntimeError):pass
def qty(value):
    if isinstance(value,bool):raise ExitFillConsistencyBlocked("invalid_quantity")
    try:x=Decimal(str(value))
    except (InvalidOperation,ValueError,TypeError) as exc:raise ExitFillConsistencyBlocked("invalid_quantity") from exc
    if not x.is_finite() or x<0:raise ExitFillConsistencyBlocked("invalid_quantity")
    return x
def review(*,get,broker_base,account_verified,symbol,entry_qty,
           owned_exit_order_ids,expected_client_order_ids,
           expected_open_qty,observed_fills):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise ExitFillConsistencyBlocked("unverified_paper_reader")
    if not isinstance(observed_fills,list) or not observed_fills:
        raise ExitFillConsistencyBlocked("missing_bounded_fill_evidence")
    if not isinstance(owned_exit_order_ids,list) or not owned_exit_order_ids:
        raise ExitFillConsistencyBlocked("missing_owned_orders")
    entry=qty(entry_qty);remaining=qty(expected_open_qty)
    if entry<=0 or remaining>entry:raise ExitFillConsistencyBlocked("invalid_entry_or_remaining")
    seen=set();exit_total=Decimal(0)
    for fill in observed_fills:
        if not isinstance(fill,dict) or fill.get("symbol")!=symbol or fill.get("side")!="sell" or fill.get("order_id") not in owned_exit_order_ids:
            raise ExitFillConsistencyBlocked("unattributed_exit_fill")
        fid=fill.get("id")
        if not isinstance(fid,str) or not fid or fid in seen:
            raise ExitFillConsistencyBlocked("duplicate_or_missing_fill_id")
        seen.add(fid)
        n=qty(fill.get("qty"))
        if n<=0:raise ExitFillConsistencyBlocked("zero_fill")
        exit_total+=n
    if exit_total>entry or entry-exit_total!=remaining:
        raise ExitFillConsistencyBlocked("fill_position_quantity_disagreement")
    try:
        terminal=verify_terminal_orders(get=get,broker_base=broker_base,
            account_verified=account_verified,expected_symbol=symbol,
            owned_order_ids=owned_exit_order_ids,
            expected_client_order_ids=expected_client_order_ids)
        open_orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
        snapshot=verify_snapshot(orders=open_orders,positions=positions,
            owned_ids=owned_exit_order_ids,expected_symbol=symbol,
            expected_qty=str(remaining))
    except (ExitOrderEvidenceBlocked,SnapshotBlocked) as exc:
        raise ExitFillConsistencyBlocked("independent_broker_snapshot_unverified") from exc
    except Exception as exc:
        raise ExitFillConsistencyBlocked("broker_read_failed_closed") from exc
    if snapshot["open_order_ids"]:
        raise ExitFillConsistencyBlocked("outstanding_protective_orders")
    # Verify bounded fills agree with per-order cumulative fill quantities.
    # Multiple orders may fill; no aggregation beyond exact owned identities.
    totals={oid:Decimal(0) for oid in owned_exit_order_ids}
    for fill in observed_fills:totals[fill["order_id"]]+=qty(fill["qty"])
    for order in terminal["orders"]:
        if totals[order["order_id"]]!=qty(order["filled_qty"]):
            raise ExitFillConsistencyBlocked("fill_order_quantity_disagreement")
    return {"status":"READ_ONLY_EXIT_FILL_CONSISTENCY",
            "terminal_orders_verified":True,
            "bounded_fill_quantity_consistent":True,
            "observed_remaining_qty":str(remaining),
            "bounded_snapshot_zero_qty":remaining==0,
            "position_flat_verified":False,
            "complete_fill_history_verified":False,
            "account_exclusive_use_verified":False,
            "manual_reconciliation_required":True,
            "retry_cancel":False,"retry_close":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
