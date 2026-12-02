"""Fail-closed audit of inventory snapshot completeness and ambiguity.

Alpaca open-order list is limited to one page in this workflow. A short
page is NOT proof that all orders were retrieved.
"""
def inventory_completeness_diagnostic(positions, orders, page_limit=500):
    if not isinstance(positions,list) or not isinstance(orders,list):
        raise ValueError("Malformed inventory")
    if any(not isinstance(x,dict) for x in positions+orders):
        raise ValueError("Malformed entries")
    if not isinstance(page_limit,int) or isinstance(page_limit,bool) or page_limit<1:
        raise ValueError("Invalid page limit")
    seen=set()
    duplicates=0
    missing_ids=0
    missing_symbols=0
    for order in orders:
        oid=order.get("id")
        if not isinstance(oid,str) or not oid:
            missing_ids+=1
        elif oid in seen:
            duplicates+=1
        else:
            seen.add(oid)
        if not isinstance(order.get("symbol"),str) or not order.get("symbol"):
            missing_symbols+=1
    return {"open_orders_at_page_limit":len(orders)>=page_limit,
            "open_orders_missing_ids_count":missing_ids,
            "open_orders_duplicate_ids_count":duplicates,
            "open_orders_missing_symbols_count":missing_symbols,
            "open_orders_completeness_verified":False,
            "portfolio_inventory_snapshot_consistent":False,
            "execution_ready":False}
