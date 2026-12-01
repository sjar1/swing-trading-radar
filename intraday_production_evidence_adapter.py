"""Conservative adapter from existing read-only diagnostic outputs to launch blockers.

This is an offline integration boundary, NOT a live broker/database probe.
Never treats a bounded clean snapshot as lifetime/ownership certification.
"""
from intraday_launch_readiness import assess, ReadinessEvidenceError

def assess_diagnostics(*, identity, backfill, reconciliation, schema):
    if not all(isinstance(x, dict) for x in (identity, backfill, reconciliation, schema)):
        raise ReadinessEvidenceError("invalid_diagnostic_inputs")
    if identity.get("execution_enabled") is not False or backfill.get("execution_enabled") is not False or reconciliation.get("execution_enabled") is not False or schema.get("execution_enabled") is not False:
        raise ReadinessEvidenceError("unsafe_execution_evidence")
    if any(type(x.get("broker_writes")) is not int or x["broker_writes"] != 0 for x in (identity, backfill)):
        raise ReadinessEvidenceError("unsafe_broker_write_evidence")
    if type(schema.get("database_writes_committed")) is not int or schema["database_writes_committed"] != 0:
        raise ReadinessEvidenceError("unsafe_database_write_evidence")
    if identity.get("entry_permitted") is not False or backfill.get("entry_permitted") is not False or reconciliation.get("safe_to_trade") is not False:
        raise ReadinessEvidenceError("unsafe_entry_evidence")
    if reconciliation.get("problems") != [] or reconciliation.get("durable_session_blocked") is not True:
        raise ReadinessEvidenceError("reconciliation_conflict_or_unblocked_session")
    if schema.get("status") != "durable_schema_readable" or type(schema.get("unblocked_session_count")) is not int or schema["unblocked_session_count"] != 0:
        raise ReadinessEvidenceError("schema_or_session_not_blocked")
    if identity.get("status") != "identity_verified_read_only" or identity.get("account_identity_verified") is not True:
        raise ReadinessEvidenceError("identity_not_verified")
    if backfill.get("status") != "bounded_history_observed" or backfill.get("requested_window_covered") is not True:
        raise ReadinessEvidenceError("bounded_history_not_covered")
    if type(backfill.get("window_count")) is not int or backfill["window_count"] < 1:
        raise ReadinessEvidenceError("invalid_window_count")
    evidence = {
        "account_identity_verified": True,
        "bounded_history_covered": True,
        "account_lifetime_history_verified": False,
        "exclusive_account_use_verified": False,
        "position_attribution_verified": False,
        "persisted_heartbeat_verified": False,
        "independent_reconciliation_verified": False,
        "protective_exits_certified": False,
        "single_order_pilot_certified": False,
        "execution_enabled": False, "entry_permitted": False,
        "broker_writes": 0, "database_writes": 0,
    }
    result = assess(evidence)
    result["source"] = "BOUNDED_DIAGNOSTICS_OFFLINE_ADAPTER"
    result["durable_schema_readable"] = True
    result["daily_reconciliation_observed"] = True
    return result
