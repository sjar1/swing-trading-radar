"""Validate consolidated PAPER audit artifacts without connecting to a broker."""
import argparse
import json
from pathlib import Path

REQUIRED_FALSE = ("orders_enabled", "execution_ready", "risk_certified", "live_broker_verified")
VALID_STATUS = {"BLOCKED", "EVIDENCE_COMPLETE_NOT_AUTHORIZED"}

def validate(report, require_no_snapshot=False):
    if not isinstance(report, dict):
        raise ValueError("report_must_be_object")
    if report.get("status") not in VALID_STATUS:
        raise ValueError("unknown_status")
    if any(report.get(k) is not False for k in REQUIRED_FALSE):
        raise ValueError("execution_or_certification_invariant")
    blockers = report.get("blockers")
    if not isinstance(blockers, list) or any(not isinstance(x, str) or not x for x in blockers):
        raise ValueError("invalid_blockers")
    if len(blockers) != len(set(blockers)) or report.get("blocker_count") != len(blockers):
        raise ValueError("blocker_count_mismatch")
    if blockers and report["status"] != "BLOCKED":
        raise ValueError("blockers_not_reflected_in_status")
    if not blockers and report["status"] != "EVIDENCE_COMPLETE_NOT_AUTHORIZED":
        raise ValueError("empty_blockers_status_mismatch")
    source = report.get("evidence_source")
    if source not in ("no_snapshot", "offline_snapshot", "invalid_snapshot"):
        raise ValueError("unknown_evidence_source")
    if source == "no_snapshot" and "no_broker_snapshot_provided" not in blockers:
        raise ValueError("missing_offline_snapshot_blocker")
    if source == "invalid_snapshot" and "invalid_snapshot" not in blockers:
        raise ValueError("missing_invalid_snapshot_blocker")
    if require_no_snapshot and source != "no_snapshot":
        raise ValueError("expected_no_snapshot")
    for key in ("options_position_count", "active_options_order_count"):
        if key in report and (type(report[key]) is not int or report[key] < 0):
            raise ValueError("invalid_aggregate_count")
    if "stop_coverage" in report and not isinstance(report["stop_coverage"], dict):
        raise ValueError("invalid_stop_coverage")
    if report.get("status") == "EVIDENCE_COMPLETE_NOT_AUTHORIZED" and source != "offline_snapshot":
        raise ValueError("complete_evidence_requires_offline_snapshot")
    return True

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report")
    parser.add_argument("--require-no-snapshot", action="store_true")
    args = parser.parse_args()
    validate(json.loads(Path(args.report).read_text(encoding="utf-8")), args.require_no_snapshot)
    print("Offline PAPER report invariants verified; no live certification or orders")

if __name__ == "__main__":
    main()
