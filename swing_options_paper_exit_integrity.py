"""Privacy-safe, fail-closed protective-exit integrity diagnostics (read-only)."""
from decimal import Decimal, InvalidOperation
from swing_options_paper_linked_protection import ACTIVE

def number(v):
    try:
        if isinstance(v,bool):return None
        n=Decimal(str(v))
        return n if n.is_finite() and n>=0 else None
    except (ValueError,TypeError,InvalidOperation):return None

def inspect_exit_integrity(positions,orders):
    base={"protective_exit_integrity_verified":False,"protective_coverage_verified":False,
          "orders_enabled":False,"execution_ready":False}
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {**base,"protective_exit_integrity_blockers":["invalid_inventory"]}
    counters={k:0 for k in ("positions","no_stop_candidate","stop_candidate_unverified",
        "linked_exit_uncertain","stop_trigger_missing_or_invalid","stop_quantity_unverified",
        "stop_quantity_below_position","stop_quantity_above_position","multiple_stop_candidates",
        "stop_limit_gap_risk","trailing_stop_dynamic_trigger","exit_quantity_overlap","invalid_position")}
    blockers=set(["stop_trigger_not_guaranteed_execution"])
    seen=set()
    for p in positions:
        if p.get("asset_class")!="us_equity":continue
        counters["positions"]+=1
        sym=p.get("symbol");side=p.get("side");qty=number(p.get("qty"))
        if not isinstance(sym,str) or not sym or sym in seen or side not in ("long","short") or qty is None or qty==0:
            counters["invalid_position"]+=1;blockers.add("invalid_position_evidence");continue
        seen.add(sym)
        direction="sell" if side=="long" else "buy"
        exits=[o for o in orders if o.get("asset_class")=="us_equity" and o.get("symbol")==sym and o.get("side")==direction and o.get("status") in ACTIVE]
        stops=[o for o in exits if o.get("type") in ("stop","stop_limit","trailing_stop")]
        if not stops:
            counters["no_stop_candidate"]+=1;blockers.add("no_visible_stop_candidate")
        else:
            counters["stop_candidate_unverified"]+=1
        if len(stops)>1:
            counters["multiple_stop_candidates"]+=1;blockers.add("multiple_stop_candidates")
        if any(o.get("order_class") not in (None,"simple") or o.get("parent_order_id") or o.get("legs") is not None for o in exits):
            counters["linked_exit_uncertain"]+=1;blockers.add("linked_exit_relationship_unverified")
        remaining=[]
        for o in exits:
            q=number(o.get("qty"));f=number(o.get("filled_qty"))
            remaining.append(q-f if q is not None and f is not None and q>f else None)
        if remaining and all(v is not None for v in remaining) and sum(remaining)>qty:
            counters["exit_quantity_overlap"]+=1;blockers.add("exit_quantity_overlap_requires_review")
        if stops:
            amounts=[]
            for o in stops:
                q=number(o.get("qty"));f=number(o.get("filled_qty"))
                amounts.append(q-f if q is not None and f is not None and q>f else None)
            if any(v is None for v in amounts):
                counters["stop_quantity_unverified"]+=1;blockers.add("stop_remaining_quantity_invalid")
            else:
                total=sum(amounts)
                if total<qty:
                    counters["stop_quantity_below_position"]+=1;blockers.add("stop_quantity_insufficient")
                elif total>qty:
                    counters["stop_quantity_above_position"]+=1;blockers.add("stop_quantity_exceeds_position")
            if any(o.get("type")=="trailing_stop" for o in stops):
                counters["trailing_stop_dynamic_trigger"]+=1;blockers.add("trailing_stop_trigger_dynamic")
            if any(o.get("type")=="stop_limit" for o in stops):
                counters["stop_limit_gap_risk"]+=1;blockers.add("stop_limit_may_not_fill")
            if any(o.get("type")!="trailing_stop" and (number(o.get("stop_price")) is None or number(o.get("stop_price"))==0) for o in stops):
                counters["stop_trigger_missing_or_invalid"]+=1;blockers.add("stop_trigger_unavailable")
    return {**base,**{"exit_integrity_"+k+"_count":v for k,v in counters.items()},
            "protective_exit_integrity_blockers":sorted(blockers)}
