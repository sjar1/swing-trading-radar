"""Fail-closed end-to-end PAPER pilot readiness audit (no execution).

Component test success is not an execution certificate. Independently audits
production gates, integration evidence and simulated failure-path coverage.
"""
from intraday_pilot_execution_certification import assess
from intraday_paper_integration_readiness import REQUIRED_EVIDENCE
class EndToEndCertificationBlocked(RuntimeError):pass
SCENARIOS=("submission_timeout_no_retry","ack_identity_mismatch_blocked",
           "restart_preserves_unknown_state","cancel_timeout_no_retry",
           "close_timeout_no_retry","partial_fill_requires_attribution",
           "foreign_order_blocks_recovery","open_protection_blocks_close",
           "terminal_order_verified","flatness_requires_fill_history")
def audit(*,component_evidence,scenario_results):
    if not isinstance(component_evidence,dict) or set(component_evidence)!=set(REQUIRED_EVIDENCE):
        raise EndToEndCertificationBlocked("incomplete_component_evidence")
    if not isinstance(scenario_results,dict) or set(scenario_results)!=set(SCENARIOS):
        raise EndToEndCertificationBlocked("incomplete_failure_scenario_matrix")
    if any(type(v) is not bool for v in (*component_evidence.values(),*scenario_results.values())):
        raise EndToEndCertificationBlocked("invalid_evidence_type")
    certification=assess()
    blockers=["component:"+k for k,v in component_evidence.items() if not v]
    blockers+=["scenario:"+k for k,v in scenario_results.items() if not v]
    blockers+=["production:"+k for k in certification["blockers"]]
    # Even all-green self-reported evidence cannot override production gate.
    return {"status":"END_TO_END_READ_ONLY_AUDIT",
            "component_checks_passed":sum(component_evidence.values()),
            "scenario_checks_passed":sum(scenario_results.values()),
            "component_checks_total":len(REQUIRED_EVIDENCE),
            "scenario_checks_total":len(SCENARIOS),
            "blockers":blockers,
            "certified_for_single_order":False,
            "production_execution_gate_open":False,
            "broker_protective_exit_executed":False,
            "live_paper_rehearsal_verified":False,
            "execution_enabled":False,"automatic_trading_enabled":False,
            "broker_writes":0,"database_writes":0}
def current_status():
    return audit(component_evidence={k:False for k in REQUIRED_EVIDENCE},
                 scenario_results={k:False for k in SCENARIOS})
