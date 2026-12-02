"""Fail-closed read-only stock order role classification.

Roles describe evidence, not protection or permission to trade. Never exposes
symbols, order IDs, or account identifiers in summary.
"""
from swing_options_paper_portfolio_reconciliation import amount
from swing_options_paper_linked_protection import ACTIVE

def classify_stock_orders(positions,orders):
    if not isinstance(positions,list) or not isinstance(orders,list) or any(not isinstance(x,dict) for x in positions+orders):
        return {"order_roles_verified":False,"blockers":["invalid_inventory"],"orders_enabled":False,"execution_ready":False}
    blockers=[]
    position_map={}
    for p in positions:
        if p.get("asset_class")!="us_equity":continue
        s=p.get("symbol");q=amount(p.get("qty"))
        if not isinstance(s,str) or not s or q is None or q==0 or s in position_map:
            blockers.append("ambiguous_stock_inventory")
            continue
        position_map[s]=q
    counts={"entry_candidate":0,"protective_stop_candidate":0,"profit_exit_candidate":0,"other_exit_candidate":0,"ambiguous":0,"non_stock":0}
    for o in orders:
        if o.get("asset_class")!="us_equity":
            counts["non_stock"]+=1
            if o.get("asset_class")!="us_option":blockers.append("unknown_order_asset_class")
            continue
        symbol=o.get("symbol");side=o.get("side");kind=o.get("type")
        q=amount(o.get("qty"));filled=amount(o.get("filled_qty"))
        if (o.get("status") not in ACTIVE or not isinstance(symbol,str) or not symbol
            or side not in ("buy","sell") or q is None or filled is None
            or q<=0 or filled<0 or filled>=q):
            counts["ambiguous"]+=1;blockers.append("invalid_active_stock_order");continue
        position=position_map.get(symbol)
        if position is None:
            if side=="buy":
                counts["entry_candidate"]+=1
            else:
                counts["ambiguous"]+=1;blockers.append("sell_without_visible_position")
            continue
        exit_side="sell" if position>0 else "buy"
        if side!=exit_side:
            counts["entry_candidate"]+=1
            blockers.append("same_direction_order_changes_exposure")
        elif kind in ("stop","stop_limit","trailing_stop"):
            counts["protective_stop_candidate"]+=1
            blockers.append("stop_candidate_not_verified_protection")
        elif kind=="limit":
            counts["profit_exit_candidate"]+=1
            blockers.append("limit_exit_not_guaranteed_profit")
        else:
            counts["other_exit_candidate"]+=1
            blockers.append("other_exit_not_verified")
        if o.get("order_class") not in (None,"simple") or o.get("parent_order_id") or o.get("legs") is not None:
            blockers.append("linked_order_role_unverified")
    return {**{f"stock_orders_{k}_count":v for k,v in counts.items()},
            "order_roles_verified":False,
            "protective_coverage_verified":False,
            "blockers":sorted(set(blockers)),
            "orders_enabled":False,"execution_ready":False}
