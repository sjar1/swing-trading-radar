"""Fail-closed, aggregate-only comparison of PAPER history and ownership evidence.

No broker access, database access, identifiers, or execution authorization.
"""
class ReconciliationEvidenceBlocked(ValueError):
    pass

def _count(source, key):
    value = source.get(key)
    if type(value) is not int or value < 0:
        raise ReconciliationEvidenceBlocked("invalid_count")
    return value

def reconcile(*, backfill, coverage, ownership):
    if not all(isinstance(x, dict) for x in (backfill, coverage, ownership)):
        raise ReconciliationEvidenceBlocked("invalid_evidence")
    if backfill.get("status") != "bounded_history_observed":
        raise ReconciliationEvidenceBlocked("backfill_not_observed")
    if backfill.get("requested_window_covered") is not True:
        raise ReconciliationEvidenceBlocked("backfill_gap")
    if coverage.get("requested_window_covered") is not True or coverage.get("coverage_gap_detected") is not False:
        raise ReconciliationEvidenceBlocked("coverage_gap")
    if ownership.get("status") not in ("SNAPSHOT_NO_VISIBLE_CONFLICT", "OWNERSHIP_CONFLICT_DETECTED"):
        raise ReconciliationEvidenceBlocked("ownership_not_observed")
    if ownership.get("account_identity_verified") is not True:
        raise ReconciliationEvidenceBlocked("identity_not_verified")
    for source in (backfill, coverage, ownership):
        if source.get("broker_writes") is not 0 or source.get("execution_enabled") is not False:
            raise ReconciliationEvidenceBlocked("unsafe_evidence")
    if ownership.get("database_writes") is not 0 or ownership.get("safe_to_trade") is not False:
        raise ReconciliationEvidenceBlocked("unsafe_ownership_evidence")
    if backfill.get("entry_permitted") is not False or coverage.get("entry_permitted") is not False:
        raise ReconciliationEvidenceBlocked("unsafe_history_evidence")
    if backfill.get("account_history_complete") is not False or coverage.get("account_history_complete") is not False:
        raise ReconciliationEvidenceBlocked("unexpected_history_certification")
    if ownership.get("position_attribution_certified") is not False:
        raise ReconciliationEvidenceBlocked("unexpected_attribution_certification")
    windows = _count(backfill, "window_count")
    covered_windows = _count(coverage, "observed_window_count")
    if windows == 0 or windows != covered_windows:
        raise ReconciliationEvidenceBlocked("window_count_mismatch")
    fills = _count(backfill, "observed_fill_count")
    orders = _count(ownership, "open_order_count")
    positions = _count(ownership, "position_count")
    foreign = ownership.get("foreign_open_order_ids")
    unmatched = ownership.get("unmatched_position_symbols")
    if not isinstance(foreign, list) or not isinstance(unmatched, list):
        raise ReconciliationEvidenceBlocked("invalid_conflict_evidence")
    if any(not isinstance(v, str) or not v for v in foreign + unmatched):
        raise ReconciliationEvidenceBlocked("invalid_conflict_evidence")
    if len(foreign) > orders or len(unmatched) > positions:
        raise ReconciliationEvidenceBlocked("conflict_count_exceeds_snapshot")
    conflict = bool(foreign or unmatched)
    if conflict != (ownership["status"] == "OWNERSHIP_CONFLICT_DETECTED"):
        raise ReconciliationEvidenceBlocked("conflicting_ownership_status")
    blockers = ["account_lifetime_history_unverified", "position_attribution_unverified",
                "exclusive_account_use_unverified", "durable_heartbeat_unverified",
                "protective_exits_not_certified", "single_order_pilot_not_certified"]
    if conflict:
        blockers.append("foreign_activity_or_unmatched_positions")
    if fills:
        blockers.append("observed_fills_require_durable_attribution")
    if orders or positions:
        blockers.append("open_exposure_requires_reconciliation")
    return {
        "status": "BOUNDED_READ_ONLY_RECONCILIATION",
        "window_count": windows, "observed_fill_count": fills,
        "open_order_count": orders, "position_count": positions,
        "foreign_open_order_count": len(foreign),
        "unmatched_position_count": len(unmatched),
        "remaining_blockers": blockers,
        "account_history_complete": False, "position_attribution_certified": False,
        "single_order_pilot_certified": False, "entry_permitted": False,
        "execution_enabled": False, "broker_writes": 0, "database_writes": 0,
    }
