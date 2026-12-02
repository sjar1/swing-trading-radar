"""Bounded GET-only follow-up for linked Alpaca PAPER orders.

Individual order responses are in-memory only; summaries omit symbols and IDs.
Never infers verified protective coverage from missing or incomplete legs.
"""
import re
from urllib.parse import urlencode
from swing_options_paper_nested_orders import inspect_nested_orders

UUID=re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
LINKED={"bracket","oco","oto"}
MAX_LOOKUPS=10

def inspect_individual_linked_orders(fetch, paper, orders):
    if not isinstance(orders,list) or any(not isinstance(o,dict) for o in orders):
        return {"individual_order_lookup_verified":False,"individual_order_lookup_blockers":["invalid_order_inventory"],"orders_enabled":False,"execution_ready":False}
    candidates=[o for o in orders if o.get("order_class") in LINKED or o.get("parent_order_id") or o.get("legs") is not None]
    blockers=[]
    if len(candidates)>MAX_LOOKUPS:
        blockers.append("linked_order_lookup_limit_exceeded")
    results=[]
    for order in candidates[:MAX_LOOKUPS]:
        oid=order.get("id")
        if not isinstance(oid,str) or not UUID.fullmatch(oid):
            blockers.append("linked_order_id_not_valid_uuid")
            continue
        try:
            detail=fetch(paper+"/v2/orders/"+oid+"?"+urlencode({"nested":"true"}))
        except Exception:
            blockers.append("individual_order_get_unavailable")
            continue
        if not isinstance(detail,dict) or detail.get("id")!=oid:
            blockers.append("individual_order_response_mismatch")
            continue
        results.append(detail)
        if detail.get("symbol")!=order.get("symbol") or detail.get("side")!=order.get("side"):
            blockers.append("individual_order_identity_fields_mismatch")
    nested=inspect_nested_orders(results)
    blockers.extend(nested["blockers"])
    if any(o.get("order_class") in LINKED and not isinstance(o.get("legs"),list) for o in results):
        blockers.append("linked_detail_missing_nested_legs")
    return {
        "individual_order_lookup_verified":not blockers and len(results)==len(candidates),
        "individual_order_lookup_blockers":sorted(set(blockers)),
        "individual_order_lookup_candidate_count":len(candidates),
        "individual_order_lookup_completed_count":len(results),
        "individual_order_nested_children_observed":nested["nested_child_order_count"],
        "individual_order_nested_stop_candidates":nested["active_nested_stop_candidate_count"],
        "individual_order_protection_verified":False,
        "orders_enabled":False,"execution_ready":False
    }
