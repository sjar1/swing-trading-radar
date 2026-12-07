"""Read-only interpretation of Alpaca PAPER diagnostic output.

Never converts a successful network observation into trading authorization.
Input is deliberately aggregate-only and output has no broker identifiers.
"""
import json
import sys

REQUIRED_BOOLEAN = (
    "account_identity_verified", "window_exhausted",
    "account_history_complete", "position_attribution_certified",
    "dedicated_account_proven", "reconciliation_heartbeat_healthy",
    "restart_clear", "entry_permitted", "execution_enabled",
)
COUNT_FIELDS = ("activity_count", "order_count", "position_count",
                "open_order_count", "broker_writes")
BLOCKER_FIELDS = (
    ("account_identity_verified", "identity_unverified"),
    ("window_exhausted", "history_window_not_exhausted"),
    ("account_history_complete", "history_not_certified"),
    ("position_attribution_certified", "attribution_not_certified"),
    ("dedicated_account_proven", "dedicated_use_not_proven"),
    ("reconciliation_heartbeat_healthy", "heartbeat_not_verified"),
    ("restart_clear", "restart_not_clear"),
)

class DiagnosticEvidenceError(ValueError):
    pass

def review(snapshot):
    if not isinstance(snapshot, dict):
        raise DiagnosticEvidenceError("invalid_diagnostic_snapshot")
    if snapshot.get("mode") != "PAPER_READ_ONLY" or snapshot.get("status") != "window_observed":
        raise DiagnosticEvidenceError("not_successful_read_only_observation")
    for field in REQUIRED_BOOLEAN:
        if type(snapshot.get(field)) is not bool:
            raise DiagnosticEvidenceError("invalid_boolean_field")
    for field in COUNT_FIELDS:
        if type(snapshot.get(field)) is not int or snapshot[field] < 0:
            raise DiagnosticEvidenceError("invalid_count_field")
    if snapshot["broker_writes"] != 0 or snapshot["execution_enabled"] or snapshot["entry_permitted"]:
        raise DiagnosticEvidenceError("non_read_only_or_authorized_execution")
    reported = snapshot.get("restart_blockers")
    if not isinstance(reported, list) or any(not isinstance(x, str) or not x for x in reported):
        raise DiagnosticEvidenceError("invalid_restart_blockers")
    if snapshot["restart_clear"] and reported:
        raise DiagnosticEvidenceError("contradictory_restart_snapshot")
    blockers = [reason for field, reason in BLOCKER_FIELDS if not snapshot[field]]
    if snapshot["open_order_count"]:
        blockers.append("open_orders_require_reconciliation")
    if snapshot["position_count"]:
        blockers.append("positions_require_reconciliation")
    for blocker in reported:
        if blocker not in blockers:
            blockers.append("unclassified_restart_blocker")
            break
    return {
        "observation_valid": True,
        "status": "READ_ONLY_OBSERVATION_NOT_EXECUTION_CERTIFICATION",
        "observed_counts": {key: snapshot[key] for key in COUNT_FIELDS},
        "remaining_evidence_gaps": blockers,
        "reported_restart_blockers": sorted(set(reported)),
        "follow_up": "Continue bounded GET-only history/ownership review; do not permit orders.",
        "single_order_pilot_certified": False,
        "entry_permitted": False,
        "execution_enabled": False,
        "broker_writes": 0,
    }

def main():
    try:
        raw = sys.stdin.read()
        report = review(json.loads(raw))
        print(json.dumps(report, sort_keys=True))
        return 0
    except (DiagnosticEvidenceError, ValueError, TypeError) as exc:
        print(json.dumps({
            "status": "EVIDENCE_REVIEW_BLOCKED",
            "reason": type(exc).__name__,
            "single_order_pilot_certified": False,
            "execution_enabled": False,
            "entry_permitted": False,
            "broker_writes": 0,
        }, sort_keys=True))
        return 3

if __name__ == "__main__":
    sys.exit(main())
