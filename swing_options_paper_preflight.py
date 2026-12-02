"""PAPER options preflight policy. Pure calculations; no broker calls or order submission."""
from decimal import Decimal, InvalidOperation
from datetime import date, datetime, timezone

def dec(v):
    try:
        x=Decimal(str(v))
        return x if x.is_finite() else None
    except (ValueError,TypeError,InvalidOperation):
        return None

def assess_paper_option_intent(intent,account,inventory,now,enabled=False):
    """Fail closed. An approval here is *never* authority to submit an order."""
    blockers=[]
    if enabled is not False:
        blockers.append("paper_options_kill_switch_not_off")
    if not isinstance(intent,dict) or not isinstance(account,dict) or not isinstance(inventory,dict) or not isinstance(now,datetime) or now.tzinfo is None:
        return {"preflight_eligible":False,"blockers":["invalid_inputs"],"orders_enabled":False,"execution_ready":False}
    if intent.get("asset_class")!="us_option":
        blockers.append("not_an_option")
    if intent.get("side")!="buy" or intent.get("position_intent")!="buy_to_open":
        blockers.append("unsupported_opening_direction")
    if intent.get("type")!="limit":
        blockers.append("limit_only")
    if intent.get("environment")!="paper":
        blockers.append("paper_only")
    qty=dec(intent.get("qty"))
    limit=dec(intent.get("limit_price"))
    multiplier=dec(intent.get("multiplier"))
    equity=dec(account.get("equity"))
    if qty is None or qty<=0 or qty!=qty.to_integral_value():
        blockers.append("invalid_contract_quantity")
    if limit is None or limit<=0:
        blockers.append("invalid_limit_price")
    if multiplier!=100:
        blockers.append("nonstandard_multiplier")
    if equity is None or equity<=0:
        blockers.append("invalid_equity")
    try:
        expiration=date.fromisoformat(intent["expiration_date"])
        dte=(expiration-now.astimezone(timezone.utc).date()).days
        if not 30<=dte<=60:
            blockers.append("outside_30_60_dte")
    except (KeyError,ValueError,TypeError):
        blockers.append("invalid_expiration")
    if intent.get("option_type") not in ("call","put"):
        blockers.append("invalid_option_type")
    if not isinstance(intent.get("symbol"),str) or not intent["symbol"]:
        blockers.append("missing_contract_symbol")
    if intent.get("quote_fresh_verified") is not True:
        blockers.append("quote_unverified")
    if intent.get("contract_verified") is not True:
        blockers.append("contract_unverified")
    if intent.get("exit_plan_verified") is not True:
        blockers.append("exit_plan_unverified")
    if inventory.get("complete") is not True:
        blockers.append("inventory_incomplete")
    if inventory.get("risk_verified") is not True:
        blockers.append("portfolio_risk_unverified")
    existing=dec(inventory.get("options_premium_exposure"))
    combined=dec(inventory.get("combined_risk"))
    pending=dec(inventory.get("pending_options_premium"))
    if any(x is None or x<0 for x in (existing,combined,pending)):
        blockers.append("exposure_unverified")
    if all(x is not None for x in (qty,limit,multiplier,equity,existing,pending,combined)) and qty>0 and limit>0 and multiplier==100 and equity>0 and existing>=0 and pending>=0 and combined>=0:
        premium=qty*limit*multiplier
        if premium>equity*Decimal("0.01"):
            blockers.append("one_percent_trade_cap")
        if premium+existing+pending>equity*Decimal("0.10"):
            blockers.append("ten_percent_options_cap")
        if premium+combined>equity*Decimal("0.06"):
            blockers.append("six_percent_combined_risk_cap")
    return {"preflight_eligible":not blockers,"blockers":blockers,
            "orders_enabled":False,"execution_ready":False,
            "not_an_order_authorization":True}
