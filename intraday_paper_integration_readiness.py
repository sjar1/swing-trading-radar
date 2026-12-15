"""Read-only integration readiness gate for the single-order PAPER pilot.

Separates verified component tests from production execution certification.
No injected boolean can certify a missing broker exit executor or durable
production adapter. This module never opens a network or database connection.
"""
from intraday_pilot_execution_certification import assess

class IntegrationReadinessBlocked(RuntimeError):
    pass

REQUIRED_EVIDENCE=(
    "account_identity_verified",
    "account_exclusive_use_verified",
    "complete_broker_order_history",
    "complete_fill_attribution",
    "production_durable_attempt_adapter_verified",
    "production_ack_reconciliation_verified",
    "executable_cancel_and_close_recovery_verified",
    "end_to_end_paper_rehearsal_verified",
)

def review(evidence):
    if not isinstance(evidence,dict):
        raise IntegrationReadinessBlocked("invalid_evidence")
    if set(evidence)!=set(REQUIRED_EVIDENCE):
        raise IntegrationReadinessBlocked("missing_or_unexpected_evidence")
    if any(type(value) is not bool for value in evidence.values()):
        raise IntegrationReadinessBlocked("non_boolean_evidence")
    certification=assess()
    # Component evidence is not sufficient to override the existing hard
    # execution gate. Production adapter and flatten executor remain disabled.
    blockers=[name for name in REQUIRED_EVIDENCE if evidence[name] is not True]
    blockers.extend("certification:"+name for name in certification["blockers"])
    return {"status":"READ_ONLY_INTEGRATION_REVIEW",
            "component_evidence_complete":not any(not evidence[k] for k in REQUIRED_EVIDENCE),
            "certified_for_single_order":False,
            "blockers":blockers,
            "execution_enabled":False,
            "automatic_trading_enabled":False,
            "broker_writes":0,
            "database_writes":0,
            "authorization_override_allowed":False}

def current_status():
    return review({name:False for name in REQUIRED_EVIDENCE})
if __name__=="__main__":
    import json
    print(json.dumps(current_status(),sort_keys=True))
