"""Read-only nested Alpaca order leg inspection; no execution authority.

Root orders may include bracket/OCO/OTO children. Count and validate those
children without treating them as independently confirmed active orders.
"""
from swing_options_paper_portfolio_reconciliation import amount

ACTIVE={"new","accepted","pending_new","partially_filled","accepted_for_bidding","pending_cancel","pending_replace","held","stopped","suspended"}
LINKED={"bracket","oco","oto"}

def inspect_nested_orders(orders):
    if not isinstance(orders,list) or any(not isinstance(x,dict) for x in orders):
        return {"nested_structure_valid":False,"blockers":["invalid_nested_order_response"],"orders_enabled":False,"execution_ready":False}
    blockers=[]
    ids=set()
    children=0
    linked_roots=0
    active_child_stops=0
    linked_roots_missing_legs=0
    def visit(order,ancestors,depth):
        nonlocal children,active_child_stops
        if depth>8:
            blockers.append("nested_depth_exceeded")
            return
        oid=order.get("id")
        if not isinstance(oid,str) or not oid or oid in ids:
            blockers.append("missing_or_duplicate_nested_order_id")
        else:
            ids.add(oid)
        if oid in ancestors:
            blockers.append("nested_cycle_detected")
            return
        legs=order.get("legs")
        if legs is None:
            return
        if not isinstance(legs,list):
            blockers.append("malformed_nested_legs")
            return
        if len(legs)>100:
            blockers.append("nested_leg_count_exceeded")
            return
        for child in legs:
            if not isinstance(child,dict):
                blockers.append("malformed_nested_child")
                continue
            children+=1
            if child.get("status") in ACTIVE and child.get("type") in ("stop","stop_limit","trailing_stop"):
                qty=amount(child.get("qty"))
                filled=amount(child.get("filled_qty"))
                if qty is not None and filled is not None and qty>0 and 0<=filled<qty:
                    active_child_stops+=1
                else:
                    blockers.append("nested_stop_remaining_quantity_unverified")
            visit(child,ancestors|({oid} if isinstance(oid,str) else set()),depth+1)
    for order in orders:
        klass=order.get("order_class","simple")
        if klass in LINKED:
            linked_roots+=1
            if not isinstance(order.get("legs"),list) or not order["legs"]:
                linked_roots_missing_legs+=1
                blockers.append("linked_root_without_nested_legs")
        elif klass not in ("simple",None):
            blockers.append("unknown_root_order_class")
        visit(order,set(),0)
    return {"nested_structure_valid":not blockers,
            "blockers":sorted(set(blockers)),
            "linked_root_order_count":linked_roots,
            "linked_roots_missing_legs":linked_roots_missing_legs,
            "nested_child_order_count":children,
            "active_nested_stop_candidate_count":active_child_stops,
            "nested_protective_coverage_verified":False,
            "orders_enabled":False,"execution_ready":False,
            "not_an_order_authorization":True}
