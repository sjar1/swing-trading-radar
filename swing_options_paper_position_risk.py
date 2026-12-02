"""Offline position-level indicative stock stop exposure; never certifies maximum loss.

Only unambiguous, active, simple fixed-price stops are considered. Estimates
ignore gaps, slippage, fees, pending fills and linked-order execution risk.
"""
from decimal import Decimal
from swing_options_paper_portfolio_reconciliation import amount
from swing_options_paper_linked_protection import ACTIVE

def position_risk_evidence(positions, orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {"stock_stop_exposure_estimate_complete":False,"blockers":["invalid_inventory"],"orders_enabled":False,"execution_ready":False}
    blockers=[]
    estimated=Decimal(0)
    estimated_positions=0
    unknown_positions=0
    symbols=set()
    for p in positions:
        if p.get("asset_class")!="us_equity":
            continue
        symbol=p.get("symbol")
        qty=amount(p.get("qty"))
        entry=amount(p.get("avg_entry_price"))
        if not isinstance(symbol,str) or not symbol or symbol in symbols or qty is None or qty==0 or entry is None or entry<=0:
            blockers.append("invalid_or_duplicate_stock_position")
            unknown_positions+=1
            continue
        symbols.add(symbol)
        candidates=[o for o in orders if o.get("symbol")==symbol and o.get("type") in ("stop","stop_limit","trailing_stop") and o.get("status") in ACTIVE]
        # Linked orders are not accepted as simple stops, even if an exit leg is visible.
        if len(candidates)!=1:
            blockers.append("missing_or_ambiguous_fixed_stop")
            unknown_positions+=1
            continue
        stop=candidates[0]
        remaining=amount(stop.get("qty"))
        filled=amount(stop.get("filled_qty"))
        trigger=amount(stop.get("stop_price"))
        if (stop.get("order_class","simple")!="simple" or stop.get("legs") is not None or stop.get("parent_order_id")
            or stop.get("type") not in ("stop","stop_limit")
            or stop.get("asset_class")!="us_equity"
            or stop.get("side")!=("sell" if qty>0 else "buy")
            or remaining is None or filled is None or remaining<=0 or filled<0 or filled>=remaining
            or remaining-filled!=abs(qty) or trigger is None or trigger<=0):
            blockers.append("fixed_stop_not_reconciled")
            unknown_positions+=1
            continue
        loss_per_share=max(Decimal(0),(entry-trigger) if qty>0 else (trigger-entry))
        estimated+=abs(qty)*loss_per_share
        estimated_positions+=1
    # Even an exact stop trigger and quantity cannot cap real loss on a gap.
    blockers.append("stop_trigger_not_guaranteed_execution_price")
    if unknown_positions:
        blockers.append("some_stock_exposure_unestimated")
    return {"stock_stop_trigger_loss_estimate":str(estimated),
            "stock_positions_with_indicative_stop_estimate":estimated_positions,
            "stock_positions_without_indicative_stop_estimate":unknown_positions,
            "stock_stop_exposure_estimate_complete":False,
            "stock_maximum_loss_certified":False,
            "blockers":sorted(set(blockers)),
            "orders_enabled":False,"execution_ready":False}
