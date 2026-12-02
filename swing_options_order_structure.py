"""Read-only open-order structure diagnostics; never certifies protective linkage."""

def order_structure_diagnostic(orders):
    if not isinstance(orders,list) or any(not isinstance(o,dict) for o in orders):
        raise ValueError("Malformed orders")
    grouped=0
    nested=0
    unknown=0
    duplicate_ids=0
    ids=set()
    for o in orders:
        klass=o.get("order_class")
        if klass in ("bracket","oco","oto"):
            grouped+=1
        elif klass not in ("simple",None):
            unknown+=1
        legs=o.get("legs")
        if legs is not None:
            if not isinstance(legs,list):
                unknown+=1
            elif legs:
                nested+=1
        oid=o.get("id")
        if isinstance(oid,str) and oid:
            if oid in ids:
                duplicate_ids+=1
            ids.add(oid)
    return {"open_grouped_order_count":grouped,
            "open_orders_with_nested_legs_count":nested,
            "open_orders_unknown_structure_count":unknown,
            "duplicate_open_order_id_count":duplicate_ids,
            "nested_order_legs_fully_reconciled":False,
            "order_linkage_verified":False,
            "open_orders_completeness_verified":False,
            "execution_ready":False}
