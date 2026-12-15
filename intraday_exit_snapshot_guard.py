"""Fail-closed read-only guard for PAPER exit snapshots.

Reject ambiguous nested orders, cross-symbol netting, short positions and
incomplete ownership. This module never calls broker write endpoints.
"""
from decimal import Decimal,InvalidOperation

class SnapshotBlocked(RuntimeError):
    pass

def verify(*,orders,positions,owned_ids,expected_symbol,expected_qty):
    if not isinstance(orders,list) or not isinstance(positions,list) or not isinstance(owned_ids,list):
        raise SnapshotBlocked("invalid_snapshot")
    if not isinstance(expected_symbol,str) or not expected_symbol:
        raise SnapshotBlocked("invalid_symbol")
    if len(positions)>1:
        raise SnapshotBlocked("multiple_positions_not_attributed")
    ids=[]
    for order in orders:
        if not isinstance(order,dict) or not isinstance(order.get("id"),str) or not order["id"]:
            raise SnapshotBlocked("invalid_order")
        if order.get("legs") or order.get("symbol")!=expected_symbol:
            raise SnapshotBlocked("nested_or_other_symbol_order")
        ids.append(order["id"])
    if len(set(ids))!=len(ids) or len(set(owned_ids))!=len(owned_ids):
        raise SnapshotBlocked("duplicate_order_identity")
    if not all(isinstance(x,str) and x for x in owned_ids) or not set(ids).issubset(set(owned_ids)):
        raise SnapshotBlocked("unowned_order")
    try:
        expected=Decimal(str(expected_qty))
        actual=Decimal(str(positions[0]["qty"])) if positions else Decimal("0")
    except (InvalidOperation,ValueError,TypeError,KeyError,IndexError) as exc:
        raise SnapshotBlocked("invalid_quantity") from exc
    if not expected.is_finite() or not actual.is_finite() or expected<0 or actual<0 or expected!=actual:
        raise SnapshotBlocked("position_quantity_mismatch")
    if positions and (positions[0].get("symbol")!=expected_symbol or positions[0].get("side")!="long"):
        raise SnapshotBlocked("position_identity_or_side_mismatch")
    return {"verified":True,"symbol":expected_symbol,"qty":str(actual),
            "open_order_ids":ids,"broker_writes":0,"execution_enabled":False}
