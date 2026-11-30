"""Fail-closed read-only verification of PAPER exit order terminal statuses.

This checks order identities and status via individual broker GET responses.
It does not infer fills, position closure, or authorize broker writes.
"""
from decimal import Decimal, InvalidOperation

class ExitOrderEvidenceBlocked(RuntimeError):
    pass

TERMINAL={"canceled","expired","rejected","filled"}
CANCEL_TERMINAL={"canceled","expired","rejected"}

def verify_terminal_orders(*,get,broker_base,account_verified,expected_symbol,
                           owned_order_ids,expected_client_order_ids):
    if broker_base!="https://paper-api.alpaca.markets" or account_verified is not True or not callable(get):
        raise ExitOrderEvidenceBlocked("paper_reader_not_verified")
    if not isinstance(expected_symbol,str) or not expected_symbol:
        raise ExitOrderEvidenceBlocked("invalid_symbol")
    if not isinstance(owned_order_ids,list) or not owned_order_ids or len(set(owned_order_ids))!=len(owned_order_ids):
        raise ExitOrderEvidenceBlocked("invalid_owned_ids")
    if not isinstance(expected_client_order_ids,dict) or set(expected_client_order_ids)!=set(owned_order_ids):
        raise ExitOrderEvidenceBlocked("incomplete_client_order_mapping")
    if any(not isinstance(x,str) or not x or "/" in x or "?" in x for x in owned_order_ids):
        raise ExitOrderEvidenceBlocked("invalid_order_id")
    if any(not isinstance(v,str) or not v for v in expected_client_order_ids.values()):
        raise ExitOrderEvidenceBlocked("invalid_client_order_id")
    observed=[]
    for order_id in owned_order_ids:
        try:
            order=get("/v2/orders/"+order_id)
        except Exception as exc:
            raise ExitOrderEvidenceBlocked("broker_read_ambiguous_no_retry") from exc
        if not isinstance(order,dict) or order.get("id")!=order_id or order.get("client_order_id")!=expected_client_order_ids[order_id]:
            raise ExitOrderEvidenceBlocked("order_identity_mismatch")
        if order.get("symbol")!=expected_symbol or order.get("legs") or order.get("order_class") not in ("simple",None):
            raise ExitOrderEvidenceBlocked("order_ownership_or_structure_unverified")
        status=order.get("status")
        if status not in TERMINAL:
            raise ExitOrderEvidenceBlocked("order_not_terminal")
        try:
            qty=Decimal(str(order["qty"]))
            filled=Decimal(str(order["filled_qty"]))
        except (KeyError,InvalidOperation,TypeError,ValueError) as exc:
            raise ExitOrderEvidenceBlocked("invalid_order_quantity") from exc
        if not qty.is_finite() or not filled.is_finite() or qty<=0 or filled<0 or filled>qty:
            raise ExitOrderEvidenceBlocked("invalid_order_quantity")
        observed.append({"order_id":order_id,"status":status,"filled_qty":str(filled)})
    return {"terminal_orders_verified":True,
            "cancellation_verified":all(o["status"] in CANCEL_TERMINAL for o in observed),
            "fills_verified":False,"flat_verified":False,
            "orders":observed,"broker_writes":0,"execution_enabled":False,
            "retry_cancel":False,"retry_close":False}
