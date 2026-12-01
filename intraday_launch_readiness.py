"""Aggregate-only launch readiness assessment. Never authorizes broker execution."""
REQUIRED = ("account_identity_verified", "bounded_history_covered", "account_lifetime_history_verified",
            "exclusive_account_use_verified", "position_attribution_verified",
            "persisted_heartbeat_verified", "independent_reconciliation_verified",
            "protective_exits_certified", "single_order_pilot_certified")
class ReadinessEvidenceError(ValueError):
    pass

def assess(evidence):
    if not isinstance(evidence, dict) or set(evidence) != set(REQUIRED) | {"execution_enabled", "entry_permitted", "broker_writes", "database_writes"}:
        raise ReadinessEvidenceError("missing_or_unknown_evidence")
    if any(type(evidence[k]) is not bool for k in REQUIRED + ("execution_enabled", "entry_permitted")):
        raise ReadinessEvidenceError("invalid_boolean")
    if type(evidence["broker_writes"]) is not int or type(evidence["database_writes"]) is not int:
        raise ReadinessEvidenceError("invalid_write_count")
    if evidence["execution_enabled"] or evidence["entry_permitted"] or evidence["broker_writes"] != 0 or evidence["database_writes"] != 0:
        raise ReadinessEvidenceError("unsafe_evidence")
    blockers = [k for k in REQUIRED if evidence[k] is not True]
    return {"status": "READ_ONLY_LAUNCH_ASSESSMENT", "checks_passed": [k for k in REQUIRED if evidence[k] is True],
            "remaining_blockers": blockers, "all_evidence_present": not blockers,
            "execution_enabled": False, "entry_permitted": False,
            "single_order_pilot_authorized": False, "broker_writes": 0, "database_writes": 0}
