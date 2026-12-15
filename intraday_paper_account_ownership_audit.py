"""Read-only PAPER account ownership boundary audit.

An account snapshot can reveal conflicts, but cannot prove exclusive use,
historical completeness, or fill attribution. Never enables broker writes.
"""
class OwnershipAuditBlocked(RuntimeError):
    pass

PAPER="https://paper-api.alpaca.markets"

def audit(*,get,broker_base,expected_account_id,owned_client_order_ids,
          owned_order_ids,owned_symbols):
    if broker_base!=PAPER or not callable(get):
        raise OwnershipAuditBlocked("paper_reader_required")
    if not isinstance(expected_account_id,str) or not expected_account_id.strip():
        raise OwnershipAuditBlocked("account_identity_required")
    for values in (owned_client_order_ids,owned_order_ids,owned_symbols):
        if not isinstance(values,list) or len(values)!=len(set(map(str,values))) or any(not isinstance(x,str) or not x for x in values):
            raise OwnershipAuditBlocked("invalid_ownership_manifest")
    if any(not x.startswith("intraday-") for x in owned_client_order_ids):
        raise OwnershipAuditBlocked("invalid_strategy_client_id")
    try:
        account=get("/v2/account")
        orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
    except Exception as exc:
        raise OwnershipAuditBlocked("broker_snapshot_unavailable") from exc
    if not isinstance(account,dict) or expected_account_id.strip() not in (account.get("id"),account.get("account_number")):
        raise OwnershipAuditBlocked("account_identity_mismatch")
    if account.get("status")!="ACTIVE" or account.get("trading_blocked") is not False or account.get("account_blocked") is not False:
        raise OwnershipAuditBlocked("account_status_not_verified")
    if not isinstance(orders,list) or not isinstance(positions,list) or len(orders)>=500:
        raise OwnershipAuditBlocked("snapshot_incomplete_or_invalid")
    if any(not isinstance(o,dict) or not isinstance(o.get("id"),str) or not o["id"] or not isinstance(o.get("client_order_id"),str) or not isinstance(o.get("symbol"),str) for o in orders):
        raise OwnershipAuditBlocked("invalid_open_order")
    if len({o["id"] for o in orders})!=len(orders) or len({o["client_order_id"] for o in orders})!=len(orders):
        raise OwnershipAuditBlocked("duplicate_order_identity")
    if any(not isinstance(p,dict) or not isinstance(p.get("symbol"),str) or not p["symbol"] for p in positions):
        raise OwnershipAuditBlocked("invalid_position")
    if len({p["symbol"] for p in positions})!=len(positions):
        raise OwnershipAuditBlocked("duplicate_position_symbol")
    foreign_orders=[o["id"] for o in orders if o["id"] not in owned_order_ids or o["client_order_id"] not in owned_client_order_ids or o["symbol"] not in owned_symbols]
    # Net broker positions do not encode strategy ownership. Even a symbol
    # match is only a candidate, not proof of attribution.
    unmatched_positions=[p["symbol"] for p in positions if p["symbol"] not in owned_symbols]
    conflicts=bool(foreign_orders or unmatched_positions)
    return {"status":"OWNERSHIP_CONFLICT_DETECTED" if conflicts else "SNAPSHOT_NO_VISIBLE_CONFLICT",
            "account_identity_verified":True,"open_order_count":len(orders),
            "position_count":len(positions),"foreign_open_order_ids":foreign_orders,
            "unmatched_position_symbols":unmatched_positions,
            "account_exclusive_use_verified":False,
            "historical_order_completeness_verified":False,
            "position_attribution_certified":False,
            "safe_to_trade":False,"execution_enabled":False,
            "broker_writes":0,"database_writes":0}
