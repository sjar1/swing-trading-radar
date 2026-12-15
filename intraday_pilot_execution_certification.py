"""Offline evidence gate for a one-order PAPER pilot; never submits orders.

A passing dry run is not proof that broker submission, durable acknowledgement,
protective exits, and recovery are implemented. Require explicit implementation
evidence, rather than enabling the adapter via an environment variable.
"""
import json
import sys
from intraday_postgres_store import execution_authorized
from intraday_execution_adapter import execution_gate, AdapterBlocked
from intraday_execution_protocol import PilotState, SafetyStop

def assess():
    checks={}
    checks["durable_reservation_authorizes_execution"]=execution_authorized() is True
    try:
        execution_gate(dry_run=False,session_blocked=True,flatten_verified=True,
                       reconciliation_verified=True)
        checks["broker_submission_adapter_implemented"]=True
    except AdapterBlocked:
        checks["broker_submission_adapter_implemented"]=False
    s=PilotState("intraday-certification")
    proposal=s.submit_attempt()
    checks["protocol_submits_to_broker"]=proposal.get("broker_writes",0)>0
    checks["protocol_records_before_network"]=s.phase=="submission_unknown"
    checks["safe_timeout_no_retry"]=s.timeout().get("retry_allowed") is False
    try:
        s.submit_attempt()
        checks["ambiguous_submission_blocks_retry"]=False
    except SafetyStop:
        checks["ambiguous_submission_blocks_retry"]=True
    # Existing flatten controller explicitly refuses to close positions with
    # unverified fill attribution. No executable flattening is implemented.
    checks["verified_position_flatten_executor_implemented"]=False
    blockers=[k for k in ("durable_reservation_authorizes_execution",
                         "broker_submission_adapter_implemented",
                         "protocol_submits_to_broker",
                         "verified_position_flatten_executor_implemented")
              if not checks[k]]
    return {"certified_for_single_order":not blockers,
            "blockers":blockers,"checks":checks,"execution_enabled":False,
            "broker_writes":0,"automatic_trading_enabled":False}

def main():
    result=assess()
    print(json.dumps(result,sort_keys=True))
    return 0 if result["certified_for_single_order"] else 3

if __name__=="__main__":
    sys.exit(main())
