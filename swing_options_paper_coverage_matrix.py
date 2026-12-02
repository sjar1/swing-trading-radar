"""Aggregate, privacy-safe position-to-order coverage matrix (PAPER GET evidence only).

Candidate exits are not proof of protection. No broker mutation or order authority.
"""
from decimal import Decimal, InvalidOperation
from swing_options_paper_linked_protection import ACTIVE

def positive(value):
    try:
        if isinstance(value,bool):return None
        d=Decimal(str(value))
        return d if d.is_finite() and d>=0 else None
    except (InvalidOperation,TypeError,ValueError):return None

def coverage_matrix(positions,orders):
    base={"coverage_matrix_verified":False,"protective_coverage_verified":False,
          "orders_enabled":False,"execution_ready":False}
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {**base,"coverage_matrix_blockers":["invalid_inventory"]}
    counts={"positions":0,"positions_with_stop_candidate":0,"positions_with_profit_exit_candidate":0,
            "positions_without_stop_candidate":0,"positions_with_overlapping_exit_quantity":0,
            "positions_with_insufficient_stop_quantity":0,"positions_with_unresolved_linkage":0,
            "positions_with_ambiguous_order_quantity":0,"orphan_exit_candidates":0}
    blockers=set()
    seen=set()
    for p in positions:
        if p.get("asset_class")!="us_equity":continue
        counts["positions"]+=1
        sym=p.get("symbol")
        qty=positive(p.get("qty"))
        side=p.get("side")
        if not isinstance(sym,str) or not sym or sym in seen or qty is None or qty==0 or side not in ("long","short"):
            blockers.add("position_identity_or_quantity_ambiguous")
            counts["positions_with_ambiguous_order_quantity"]+=1
            continue
        seen.add(sym)
        exit_side="sell" if side=="long" else "buy"
        exits=[o for o in orders if o.get("asset_class")=="us_equity" and o.get("symbol")==sym
               and o.get("side")==exit_side and o.get("status") in ACTIVE]
        stops=[o for o in exits if o.get("type") in ("stop","stop_limit","trailing_stop")]
        profits=[o for o in exits if o.get("type")=="limit"]
        if stops:counts["positions_with_stop_candidate"]+=1
        else:counts["positions_without_stop_candidate"]+=1;blockers.add("stop_candidate_absent")
        if profits:counts["positions_with_profit_exit_candidate"]+=1
        quantities=[]
        for o in exits:
            q=positive(o.get("qty"));f=positive(o.get("filled_qty"))
            if q is None or f is None or q<=f or q==0:
                blockers.add("exit_remaining_quantity_ambiguous")
                counts["positions_with_ambiguous_order_quantity"]+=1
                quantities=[]
                break
            quantities.append(q-f)
        if quantities and sum(quantities)>qty:
            counts["positions_with_overlapping_exit_quantity"]+=1
            blockers.add("exit_quantities_overlap_position")
        stop_quantities=[]
        for o in stops:
            q=positive(o.get("qty"));f=positive(o.get("filled_qty"))
            if q is None or f is None or q<=f or q==0:
                stop_quantities=[];break
            stop_quantities.append(q-f)
        if stops and stop_quantities and sum(stop_quantities)<qty:
            counts["positions_with_insufficient_stop_quantity"]+=1
            blockers.add("stop_candidate_quantity_below_position")
        if any(o.get("order_class") not in (None,"simple") or o.get("parent_order_id") or o.get("legs") is not None for o in exits):
            counts["positions_with_unresolved_linkage"]+=1
            blockers.add("linked_exit_relationship_unverified")
    for o in orders:
        if o.get("asset_class")=="us_equity" and o.get("status") in ACTIVE and o.get("symbol") not in seen and o.get("side")=="sell":
            counts["orphan_exit_candidates"]+=1
            blockers.add("orphan_sell_order_requires_review")
    blockers.add("broker_stop_execution_not_guaranteed")
    return {**base,**{f"coverage_{k}_count":v for k,v in counts.items()},
            "coverage_matrix_blockers":sorted(blockers)}
