"""Read-only production durable intent and PAPER broker evidence coordinator.

Never transitions a production intent, retries a submission, or closes a position.
Database access is delegated to DurablePilotAdapter.read_intent, which uses
a read-only transaction and requires a pre-existing blocked session.
"""
from intraday_paper_durable_order_evidence import inspect as inspect_broker,DurableEvidenceBlocked,PAPER

class ProductionReconciliationBlocked(RuntimeError):pass

def review(*,read_intent,get,broker_base,account_verified,client_order_id):
    if broker_base!=PAPER or account_verified is not True:
        raise ProductionReconciliationBlocked("paper_identity_required")
    if not callable(read_intent) or not callable(get):
        raise ProductionReconciliationBlocked("read_only_adapters_required")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or len(client_order_id)>128 or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in client_order_id):
        raise ProductionReconciliationBlocked("invalid_client_order_id")
    try:record=read_intent(client_order_id)
    except Exception as exc:
        raise ProductionReconciliationBlocked("durable_intent_read_failed") from exc
    if not isinstance(record,(tuple,list)) or len(record)!=2:
        raise ProductionReconciliationBlocked("invalid_durable_record")
    state,broker_id=record
    if state=="reserved":
        # A reserved intent is NOT permission to query-and-retry a POST.
        raise ProductionReconciliationBlocked("reserved_intent_requires_manual_review")
    try:
        evidence=inspect_broker(get=get,broker_base=broker_base,
            account_verified=account_verified,client_order_id=client_order_id,
            durable_state=state,durable_broker_id=broker_id)
    except DurableEvidenceBlocked as exc:
        raise ProductionReconciliationBlocked("broker_reconciliation_ambiguous_no_retry") from exc
    return {"status":"PRODUCTION_READ_ONLY_RECONCILIATION",
            "durable_state":state,"broker_status":evidence["broker_status"],
            "broker_id_consistent":evidence["durable_id_consistent"],
            "manual_reconciliation_required":True,
            "account_history_complete":False,
            "account_exclusive_use_verified":False,
            "position_attribution_certified":False,
            "protective_exit_verified":False,
            "safe_to_trade":False,"retry_submission":False,"retry_close":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
