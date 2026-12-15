"""Read-only bounded order/FILL reconciliation with fail-closed foreign activity.

A complete bounded window does NOT prove all-time completeness or exclusive
account use. This module never authorizes PAPER or live broker writes.
"""
from decimal import Decimal,InvalidOperation
from urllib.parse import urlencode
from intraday_paper_order_history_reader import fetch,OrderHistoryBlocked,PAPER
class HistoryReconciliationBlocked(RuntimeError):pass
def amount(value):
    if isinstance(value,bool):raise HistoryReconciliationBlocked("invalid_quantity")
    try:v=Decimal(str(value))
    except (ValueError,TypeError,InvalidOperation) as exc:raise HistoryReconciliationBlocked("invalid_quantity") from exc
    if not v.is_finite() or v<0:raise HistoryReconciliationBlocked("invalid_quantity")
    return v
def reconcile(*,get,broker_base,account_verified,after,until,
              owned_client_order_ids,page_size=100,max_pages=10):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise HistoryReconciliationBlocked("unverified_paper_reader")
    if not isinstance(owned_client_order_ids,list) or len(set(owned_client_order_ids))!=len(owned_client_order_ids) or any(not isinstance(x,str) or not x.startswith("intraday-") for x in owned_client_order_ids):
        raise HistoryReconciliationBlocked("invalid_owned_client_manifest")
    if type(page_size) is not int or not 1<=page_size<=100 or type(max_pages) is not int or not 1<=max_pages<=10:
        raise HistoryReconciliationBlocked("invalid_pagination")
    try:
        history=fetch(get=get,broker_base=broker_base,account_verified=True,
                      after=after,until=until,page_size=page_size,max_pages=max_pages)
    except OrderHistoryBlocked as exc:raise HistoryReconciliationBlocked("order_window_unverified") from exc
    orders=history["orders"]
    by_id={o["id"]:o for o in orders}
    if any(o["client_order_id"] not in owned_client_order_ids for o in orders):
        raise HistoryReconciliationBlocked("foreign_order_in_bounded_window")
    if set(owned_client_order_ids)!=set(o["client_order_id"] for o in orders):
        raise HistoryReconciliationBlocked("owned_manifest_not_fully_in_window")
    totals={oid:Decimal(0) for oid in by_id}
    seen=set();cursor=None;count=0
    for page in range(max_pages):
        params={"after":after,"until":until,"direction":"asc","page_size":page_size}
        if cursor is not None:params["page_token"]=cursor
        try:rows=get("/v2/account/activities/FILL?"+urlencode(params))
        except Exception as exc:raise HistoryReconciliationBlocked("fill_window_read_failed") from exc
        if not isinstance(rows,list) or len(rows)>page_size:
            raise HistoryReconciliationBlocked("invalid_fill_page")
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not row["id"] or row["id"] in seen:
                raise HistoryReconciliationBlocked("duplicate_or_invalid_fill")
            seen.add(row["id"])
            oid=row.get("order_id")
            if oid not in by_id:raise HistoryReconciliationBlocked("foreign_or_unattributed_fill")
            order=by_id[oid]
            if row.get("symbol")!=order.get("symbol") or row.get("side")!=order.get("side"):
                raise HistoryReconciliationBlocked("fill_order_identity_mismatch")
            q=amount(row.get("qty"))
            if q<=0:raise HistoryReconciliationBlocked("invalid_fill_quantity")
            totals[oid]+=q;count+=1
        if len(rows)<page_size:break
        if page+1==max_pages:raise HistoryReconciliationBlocked("fill_pagination_limit")
        cursor=rows[-1].get("id")
        if not isinstance(cursor,str) or not cursor:raise HistoryReconciliationBlocked("invalid_fill_cursor")
    else:raise HistoryReconciliationBlocked("fill_pagination_limit")
    for oid,order in by_id.items():
        q=amount(order.get("qty"));filled=amount(order.get("filled_qty"))
        if q<=0 or filled>q or totals[oid]!=filled:
            raise HistoryReconciliationBlocked("order_fill_quantity_disagreement")
    return {"status":"BOUNDED_HISTORY_RECONCILED","bounded_orders":len(orders),
            "bounded_fills":count,"bounded_pages_complete":True,
            "all_time_history_complete":False,"exclusive_account_use_verified":False,
            "position_attribution_certified":False,"safe_to_trade":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
