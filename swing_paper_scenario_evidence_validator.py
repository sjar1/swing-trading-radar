"""Validate redacted synthetic PAPER scenario evidence without broker access."""
import argparse
import json
from pathlib import Path

ALLOWED_TOP_LEVEL = {
    "suite", "scenario_count", "passed_count", "scenarios",
    "orders_enabled", "live_broker_verified",
}
ALLOWED_STATUSES = {"BLOCKED", "EVIDENCE_COMPLETE_NOT_AUTHORIZED"}
EXPECTED_SCENARIOS = {
    "no_snapshot", "invalid_snapshot", "complete_empty_offline",
    "missing_inventory_evidence", "uncovered_stock", "invalid_equity",
    "short_option_position", "option_allocation_over_limit",
    "pending_replace_order", "unpriced_buy_order",
}


def validate_scenario_evidence(report):
    if not isinstance(report, dict) or report.get("suite") != "synthetic_offline_paper_risk":
        raise ValueError("invalid_scenario_suite")
    if set(report) != ALLOWED_TOP_LEVEL:
        raise ValueError("unexpected_scenario_artifact_fields")
    if report.get("orders_enabled") is not False or report.get("live_broker_verified") is not False:
        raise ValueError("scenario_execution_or_broker_verification_enabled")
    rows = report.get("scenarios")
    if not isinstance(rows, list) or len(rows) != len(EXPECTED_SCENARIOS):
        raise ValueError("invalid_scenario_count")
    if type(report.get("scenario_count")) is not int or report["scenario_count"] != len(rows):
        raise ValueError("scenario_count_mismatch")
    if type(report.get("passed_count")) is not int or report["passed_count"] != len(rows):
        raise ValueError("scenario_pass_count_mismatch")
    names = set()
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"scenario", "status", "blocker_count", "passed"}:
            raise ValueError("invalid_scenario_row_schema")
        name = row["scenario"]
        if not isinstance(name, str) or name in names or name not in EXPECTED_SCENARIOS:
            raise ValueError("invalid_or_duplicate_scenario")
        names.add(name)
        if row["status"] not in ALLOWED_STATUSES or row["passed"] is not True:
            raise ValueError("scenario_failed_or_unknown_status")
        if type(row["blocker_count"]) is not int or row["blocker_count"] < 0:
            raise ValueError("invalid_scenario_blocker_count")
        if (row["status"] == "BLOCKED") != (row["blocker_count"] > 0):
            raise ValueError("scenario_status_blocker_mismatch")
        if name == "complete_empty_offline" and row["status"] != "EVIDENCE_COMPLETE_NOT_AUTHORIZED":
            raise ValueError("complete_scenario_must_be_offline_only")
        if name != "complete_empty_offline" and row["status"] != "BLOCKED":
            raise ValueError("risk_scenario_must_block")
    if rows[0]["scenario"] != "no_snapshot":
        raise ValueError("missing_snapshot_must_be_first")
    if names != EXPECTED_SCENARIOS:
        raise ValueError("missing_expected_scenarios")
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report")
    args = parser.parse_args()
    validate_scenario_evidence(json.loads(Path(args.report).read_text(encoding="utf-8")))
    print("Synthetic PAPER evidence validated; broker and orders remain disabled")


if __name__ == "__main__":
    main()
