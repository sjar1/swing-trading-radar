"""Fail-closed evidence provenance registry for PAPER pilot certification.

Evidence must have independently traceable provenance, not merely a true
boolean. This is an offline inventory, not verification of external sources.
No registry contents can authorize trading.
"""
from datetime import datetime,timezone
from intraday_paper_integration_readiness import REQUIRED_EVIDENCE
from intraday_end_to_end_paper_certification_audit import SCENARIOS,audit
class ProvenanceBlocked(RuntimeError):pass
REQUIRED=tuple("component:"+x for x in REQUIRED_EVIDENCE)+tuple("scenario:"+x for x in SCENARIOS)
ALLOWED_SOURCES={"github_actions","disposable_postgres","paper_broker_read_only","operator_attestation"}
def review(*,records,now):
    if not isinstance(records,dict) or set(records)!=set(REQUIRED):
        raise ProvenanceBlocked("missing_or_unexpected_provenance")
    if not isinstance(now,datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ProvenanceBlocked("invalid_review_clock")
    if now>datetime.now(timezone.utc).replace(year=now.year+1):
        raise ProvenanceBlocked("invalid_review_clock")
    verified={}
    issues=[]
    for key in REQUIRED:
        r=records[key]
        if not isinstance(r,dict) or set(r)!={"passed","source","reference","observed_at","scope"}:
            raise ProvenanceBlocked("invalid_record_shape")
        if type(r["passed"]) is not bool or r["source"] not in ALLOWED_SOURCES:
            raise ProvenanceBlocked("invalid_record_type")
        if not isinstance(r["reference"],str) or not r["reference"].strip() or len(r["reference"])>512:
            raise ProvenanceBlocked("missing_evidence_reference")
        if not isinstance(r["scope"],str) or not r["scope"].strip() or len(r["scope"])>256:
            raise ProvenanceBlocked("missing_evidence_scope")
        stamp=r["observed_at"]
        if not isinstance(stamp,datetime) or stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ProvenanceBlocked("untrusted_evidence_timestamp")
        if stamp>now:raise ProvenanceBlocked("future_dated_evidence")
        # Operator assertions and disposable test results cannot certify
        # account isolation, all-time history, or production execution.
        restricted=key in {
            "component:account_exclusive_use_verified",
            "component:complete_broker_order_history",
            "component:complete_fill_attribution",
            "component:production_durable_attempt_adapter_verified",
            "component:production_ack_reconciliation_verified",
            "component:executable_cancel_and_close_recovery_verified",
            "component:end_to_end_paper_rehearsal_verified"}
        admissible=r["passed"] and not (restricted and r["source"] in {"operator_attestation","disposable_postgres"})
        # A URL/reference is not independently authenticated by this module.
        # Even admissible records are only inventory, never certification.
        verified[key]=bool(admissible)
        if not admissible:issues.append(key+":unverified_or_insufficient_source")
    component={k:verified["component:"+k] for k in REQUIRED_EVIDENCE}
    scenario={k:verified["scenario:"+k] for k in SCENARIOS}
    base=audit(component_evidence=component,scenario_results=scenario)
    return {**base,"status":"PROVENANCE_INVENTORY_NOT_CERTIFICATION",
            "provenance_records":len(records),
            "provenance_issues":issues,
            "source_authenticity_verified":False,
            "independent_external_evidence_verified":False,
            "certified_for_single_order":False,
            "execution_enabled":False,"automatic_trading_enabled":False}
