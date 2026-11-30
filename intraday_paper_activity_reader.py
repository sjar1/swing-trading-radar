"""Read-only Alpaca PAPER FILL activity retrieval with bounded pagination.

Broker activities include order_id, not client_order_id. Bind only through an
independently supplied durable order map; do not claim complete account history.
No API writes, database writes, or execution authorization.
"""
from urllib.parse import urlencode
from decimal import Decimal,InvalidOperation

class ActivityHistoryBlocked(RuntimeError):
    pass

def fetch_paper_fills(*,get,broker_base,account_verified,after,until,
                      owned_order_clients,page_size=100,max_pages=20):
    if broker_base!="https://paper-api.alpaca.markets" or account_verified is not True or not callable(get):
        raise ActivityHistoryBlocked("paper_reader_not_verified")
    if not isinstance(after,str) or not isinstance(until,str) or not after or not until or after>=until:
        raise ActivityHistoryBlocked("invalid_time_window")
    if not isinstance(page_size,int) or isinstance(page_size,bool) or not 1<=page_size<=100:
        raise ActivityHistoryBlocked("invalid_page_size")
    if not isinstance(max_pages,int) or isinstance(max_pages,bool) or not 1<=max_pages<=20:
        raise ActivityHistoryBlocked("invalid_page_limit")
    if not isinstance(owned_order_clients,dict) or not owned_order_clients:
        raise ActivityHistoryBlocked("missing_durable_order_map")
    if any(not isinstance(k,str) or not k or not isinstance(v,str) or not v.startswith("intraday-") for k,v in owned_order_clients.items()):
        raise ActivityHistoryBlocked("invalid_durable_order_map")
    events=[]
    seen=set()
    token=None
    for page in range(max_pages):
        query={"after":after,"until":until,"direction":"asc","page_size":page_size}
        if token is not None:
            query["page_token"]=token
        path="/v2/account/activities/FILL?"+urlencode(query)
        try:
            rows=get(path)
        except Exception as exc:
            raise ActivityHistoryBlocked("broker_read_ambiguous_no_retry") from exc
        if not isinstance(rows,list) or len(rows)>page_size:
            raise ActivityHistoryBlocked("invalid_activity_page")
        for row in rows:
            if not isinstance(row,dict):
                raise ActivityHistoryBlocked("invalid_activity")
            event_id=row.get("id")
            order_id=row.get("order_id")
            if not isinstance(event_id,str) or not event_id or event_id in seen:
                raise ActivityHistoryBlocked("duplicate_or_missing_activity_id")
            seen.add(event_id)
            if not isinstance(order_id,str) or not order_id:
                raise ActivityHistoryBlocked("activity_without_order_id")
            if order_id not in owned_order_clients:
                # A foreign fill makes account-wide attribution unsafe.
                raise ActivityHistoryBlocked("foreign_account_fill")
            if not isinstance(row.get("symbol"),str) or row.get("side") not in ("buy","sell"):
                raise ActivityHistoryBlocked("invalid_activity_identity")
            try:
                qty=Decimal(str(row["qty"]))
            except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
                raise ActivityHistoryBlocked("invalid_fill_quantity") from exc
            if not qty.is_finite() or qty<=0:
                raise ActivityHistoryBlocked("invalid_fill_quantity")
            events.append({"event_id":event_id,"order_id":order_id,
                           "client_order_id":owned_order_clients[order_id],
                           "symbol":row["symbol"],"side":row["side"],"qty":str(qty)})
        if len(rows)<page_size:
            return {"fill_events":events,"window_pages_complete":True,
                    "account_history_complete":False,"execution_enabled":False,
                    "broker_writes":0,"retry_close":False}
        if page+1==max_pages:
            raise ActivityHistoryBlocked("pagination_limit_reached")
        token=rows[-1].get("id")
        if not isinstance(token,str) or not token:
            raise ActivityHistoryBlocked("missing_pagination_token")
    raise ActivityHistoryBlocked("pagination_limit_reached")
