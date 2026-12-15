"""Read-only cross-check of independent PAPER ownership and fill evidence.

A bounded activity window is never sufficient to certify account exclusivity,
complete history, position attribution, or safe broker execution.
"""
from intraday_paper_account_ownership_audit import audit as ownership_audit,OwnershipAuditBlocked,PAPER
from intraday_paper_fill_attribution_audit import inspect as fill_audit,FillAttributionBlocked
class CrossEvidenceBlocked(RuntimeError):pass
def review(*,get,broker_base,expected_account_id,owned_client_order_ids,
           owned_order_ids,owned_symbols,window_pages_complete,
           owned_orders,fill_events,positions,expected_symbol):
    if broker_base!=PAPER or not callable(get):
        raise CrossEvidenceBlocked("paper_reader_required")
    if expected_symbol not in owned_symbols:
        raise CrossEvidenceBlocked("symbol_not_in_manifest")
    try:
        ownership=ownership_audit(get=get,broker_base=broker_base,
            expected_account_id=expected_account_id,
            owned_client_order_ids=owned_client_order_ids,
            owned_order_ids=owned_order_ids,owned_symbols=owned_symbols)
        fills=fill_audit(broker_base=broker_base,
            account_verified=ownership["account_identity_verified"],
            window_pages_complete=window_pages_complete,
            owned_orders=owned_orders,fill_events=fill_events,
            positions=positions,expected_symbol=expected_symbol)
    except (OwnershipAuditBlocked,FillAttributionBlocked) as exc:
        raise CrossEvidenceBlocked("independent_evidence_failed") from exc
    if any(o.get("id") not in owned_order_ids or o.get("client_order_id") not in owned_client_order_ids
           for o in owned_orders if isinstance(o,dict)):
        raise CrossEvidenceBlocked("order_not_in_manifest")
    if ownership["position_count"]!=len(positions):
        raise CrossEvidenceBlocked("position_snapshots_disagree")
    if ownership["foreign_open_order_ids"] or ownership["unmatched_position_symbols"]:
        raise CrossEvidenceBlocked("foreign_account_activity_detected")
    if not fills["net_quantity_matches"]:
        raise CrossEvidenceBlocked("bounded_fill_net_position_mismatch")
    return {"status":"BOUNDED_CROSS_EVIDENCE_CONSISTENT",
            "account_identity_verified":True,
            "bounded_window_quantity_consistent":True,
            "visible_foreign_order_conflicts":0,
            "account_exclusive_use_verified":False,
            "complete_broker_order_history":False,
            "complete_fill_attribution":False,
            "position_attribution_certified":False,
            "safe_to_trade":False,
            "manual_reconciliation_required":True,
            "execution_enabled":False,"automatic_trading_enabled":False,
            "broker_writes":0,"database_writes":0}
