"""Production adapter gap inventory, deliberately incapable of authorizing orders.

Uses the actual production certification gate; no network, database, or
broker writes. Offline test successes do not constitute execution readiness.
"""
from intraday_pilot_execution_certification import assess
from intraday_paper_integration_readiness import REQUIRED_EVIDENCE
from intraday_end_to_end_paper_certification_audit import SCENARIOS
class AdapterReadinessBlocked(RuntimeError):pass
IMPLEMENTATION={
 "durable_reservation_authorizes_execution":"Implement reviewed session bootstrap and atomic single-use reservation; require independently verified account isolation.",
 "broker_submission_adapter_implemented":"Connect durable-before-network single-use PAPER transport with hard fail-closed authorization.",
 "protocol_submits_to_broker":"Integrate actual PAPER acknowledgment and exact client-order-id reconciliation without blind retries.",
 "verified_position_flatten_executor_implemented":"Implement independently verified protective cancellation, fill attribution and position-close recovery."
}
def review(*,component_evidence=None,scenario_results=None):
    if component_evidence is not None and (not isinstance(component_evidence,dict) or set(component_evidence)!=set(REQUIRED_EVIDENCE) or any(type(v) is not bool for v in component_evidence.values())):
        raise AdapterReadinessBlocked("invalid_component_matrix")
    if scenario_results is not None and (not isinstance(scenario_results,dict) or set(scenario_results)!=set(SCENARIOS) or any(type(v) is not bool for v in scenario_results.values())):
        raise AdapterReadinessBlocked("invalid_scenario_matrix")
    gate=assess()
    if not isinstance(gate,dict) or not isinstance(gate.get("checks"),dict):
        raise AdapterReadinessBlocked("invalid_production_gate")
    blockers=list(gate.get("blockers",[]))
    if not set(blockers).issubset(IMPLEMENTATION):
        raise AdapterReadinessBlocked("unknown_production_blocker")
    gaps=[{"check":name,"implemented":gate["checks"].get(name) is True,
           "required_work":IMPLEMENTATION[name]} for name in IMPLEMENTATION]
    components={name:False for name in REQUIRED_EVIDENCE} if component_evidence is None else component_evidence
    scenarios={name:False for name in SCENARIOS} if scenario_results is None else scenario_results
    return {"status":"PRODUCTION_ADAPTER_GAP_REVIEW",
            "implementation_gaps":gaps,
            "production_blockers":blockers,
            "missing_component_evidence":[k for k in REQUIRED_EVIDENCE if not components[k]],
            "unverified_scenarios":[k for k in SCENARIOS if not scenarios[k]],
            "offline_tests_are_not_execution_certification":True,
            "single_paper_order_authorized":False,
            "production_execution_gate_open":False,
            "automatic_trading_enabled":False,
            "execution_enabled":False,"broker_writes":0,"database_writes":0}
