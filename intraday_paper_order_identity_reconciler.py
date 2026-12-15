"""Read-only PAPER order identity reconciliation with independently fetched evidence.

No broker POST/DELETE, database writes, or inferred history completeness.
An unknown broker response remains a manual-review stop.
"""
from intraday_single_order_recovery_review import decide_recovery,RecoveryBlocked

PAPER="https://paper-api.alpaca.markets"
class BrokerReconciliationBlocked(RuntimeError):
    pass

def inspect(*,get,broker_base,account_verified,history_complete,
            client_order_id,durable_state,durable_broker_id,broker_orders):
    if broker_base!=PAPER or account_verified is not True or not callable(get):
        raise BrokerReconciliationBlocked("paper_read_only_identity_unverified")
    if not isinstance(client_order_id,str) or not client_order_id.startswith("intraday-") or any(c in client_order_id for c in "/?#"):
        raise BrokerReconciliationBlocked("invalid_client_order_id")
    if not isinstance(broker_orders,list):
        raise BrokerReconciliationBlocked("invalid_history")
    # Explicitly require the caller's independent completeness evidence; a
    # single endpoint result cannot establish historical completeness.
    if history_complete is not True:
        raise BrokerReconciliationBlocked("history_not_certified")
    try:
        individual=get("/v2/orders:by_client_order_id?client_order_id="+client_order_id)
    except Exception as exc:
        raise BrokerReconciliationBlocked("broker_read_ambiguous_no_retry") from exc
    if not isinstance(individual,dict) or individual.get("client_order_id")!=client_order_id or not isinstance(individual.get("id"),str) or not individual["id"]:
        raise BrokerReconciliationBlocked("individual_order_identity_unverified")
    matches=[o for o in broker_orders if isinstance(o,dict) and o.get("client_order_id")==client_order_id]
    if len(matches)!=1 or matches[0].get("id")!=individual["id"] or matches[0].get("status")!=individual.get("status"):
        raise BrokerReconciliationBlocked("individual_and_history_disagree")
    try:
        review=decide_recovery(client_order_id=client_order_id,
            durable_state=durable_state,durable_broker_id=durable_broker_id,
            broker_orders=broker_orders,account_verified=account_verified,
            history_complete=history_complete)
    except RecoveryBlocked as exc:
        raise BrokerReconciliationBlocked("durable_broker_reconciliation_blocked") from exc
    return {**review,"individual_order_verified":True,
            "history_completeness_independently_required":True,
            "account_exclusive_use_verified":False,
            "position_attribution_certified":False,
            "protective_exit_verified":False,
            "retry_submission":False,"execution_enabled":False,
            "broker_writes":0,"database_writes":0}
