"""Read-only PAPER broker order-history pagination and ambiguity detection.

This enumerates a bounded time window and refuses ambiguous pagination.
It never proves all-time history, account exclusivity or execution readiness.
"""
from urllib.parse import urlencode
class OrderHistoryBlocked(RuntimeError):pass
PAPER="https://paper-api.alpaca.markets"

def fetch(*,get,broker_base,account_verified,after,until,page_size=100,max_pages=20):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise OrderHistoryBlocked("paper_account_unverified")
    if not isinstance(after,str) or not isinstance(until,str) or not after or not until or after>=until:
        raise OrderHistoryBlocked("invalid_window")
    if type(page_size) is not int or not 1<=page_size<=500 or type(max_pages) is not int or not 1<=max_pages<=20:
        raise OrderHistoryBlocked("invalid_pagination")
    orders=[]
    ids=set()
    clients=set()
    cursor=None
    for page in range(max_pages):
        params={"status":"all","after":after,"until":until,"limit":page_size,
                "direction":"asc","nested":"false"}
        if cursor is not None:params["page_token"]=cursor
        try:rows=get("/v2/orders?"+urlencode(params))
        except Exception as exc:raise OrderHistoryBlocked("broker_order_read_failed") from exc
        if not isinstance(rows,list) or len(rows)>page_size:
            raise OrderHistoryBlocked("invalid_order_page")
        for order in rows:
            if not isinstance(order,dict) or not isinstance(order.get("id"),str) or not order["id"] or not isinstance(order.get("client_order_id"),str) or not order["client_order_id"] or not isinstance(order.get("symbol"),str) or not order["symbol"] or not isinstance(order.get("status"),str) or not order["status"]:
                raise OrderHistoryBlocked("invalid_order_identity")
            if order["id"] in ids or order["client_order_id"] in clients:
                raise OrderHistoryBlocked("duplicate_or_overlapping_order")
            ids.add(order["id"])
            clients.add(order["client_order_id"])
            orders.append(order)
        if len(rows)<page_size:
            return {"orders":orders,"window_pages_complete":True,
                    "window_order_count":len(orders),
                    "account_history_complete":False,"account_exclusive_use_verified":False,
                    "execution_enabled":False,"broker_writes":0}
        if page+1==max_pages:raise OrderHistoryBlocked("pagination_limit_reached")
        cursor=rows[-1].get("id")
        if not isinstance(cursor,str) or not cursor:raise OrderHistoryBlocked("missing_page_token")
    raise OrderHistoryBlocked("pagination_limit_reached")
