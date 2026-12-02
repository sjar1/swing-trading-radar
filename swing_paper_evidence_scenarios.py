"""Synthetic, credential-free end-to-end PAPER risk evidence scenario matrix."""
import argparse
import json
import os
from pathlib import Path
from swing_paper_consolidated_evidence import build_report
from swing_paper_evidence_validator import validate

FLAGS = {"inventory_complete": True, "nested_orders_verified": True,
         "price_units_verified": True, "exit_protection_verified": True}

def scenarios():
    base = {"account": {"equity": "10000"}, "positions": [],
            "orders": [], "evidence": dict(FLAGS)}
    yield "no_snapshot", {}, "BLOCKED", {"no_broker_snapshot_provided"}
    yield "invalid_snapshot", None, "BLOCKED", {"invalid_snapshot"}
    yield "complete_empty_offline", base, "EVIDENCE_COMPLETE_NOT_AUTHORIZED", set()
    yield "missing_inventory_evidence", {**base, "evidence": {}}, "BLOCKED", {
        "inventory_completeness_unverified", "linked_order_structure_unverified",
        "price_units_unverified", "protective_exit_unverified"}
    yield "uncovered_stock", {**base, "positions": [
        {"asset_class": "us_equity", "symbol": "TEST", "qty": "10"}]}, "BLOCKED", {"stop_coverage_gap"}
    yield "invalid_equity", {**base, "account": {"equity": "NaN"}}, "BLOCKED", {"equity_unverified"}
    yield "short_option_position", {**base, "positions": [
        {"asset_class": "us_option", "symbol": "SYNTHOPT", "qty": "-1"}]}, "BLOCKED", {"short_option_position_requires_defined_risk"}
    yield "option_allocation_over_limit", {**base, "positions": [
        {"asset_class": "us_option", "symbol": "SYNTHOPT", "qty": "2",
         "avg_entry_price": "6.00", "multiplier": "100"}]}, "BLOCKED", {"options_allocation_above_ten_percent"}
    yield "pending_replace_order", {**base, "orders": [
        {"id": "synthetic-1", "asset_class": "us_equity", "symbol": "TEST",
         "status": "pending_replace", "side": "sell", "qty": "10",
         "filled_qty": "0", "type": "stop"}]}, "BLOCKED", {"unsettled_cancel_replace"}
    yield "unpriced_buy_order", {**base, "orders": [
        {"id": "synthetic-2", "asset_class": "us_equity", "symbol": "TEST",
         "status": "new", "side": "buy", "qty": "10", "filled_qty": "0",
         "type": "market"}]}, "BLOCKED", {"pending_buy_order_cost_unverified"}

def run_matrix():
    results = []
    for name, snapshot, status, expected_blockers in scenarios():
        report = build_report(snapshot)
        validate(report, require_no_snapshot=(name == "no_snapshot"))
        if report["status"] != status or not expected_blockers.issubset(set(report["blockers"])):
            raise AssertionError("scenario_failed:" + name)
        if report["orders_enabled"] is not False or report["execution_ready"] is not False:
            raise AssertionError("execution_invariant_failed:" + name)
        results.append({"scenario": name, "status": report["status"],
                        "blocker_count": report["blocker_count"], "passed": True})
    return {"suite": "synthetic_offline_paper_risk", "scenario_count": len(results),
            "passed_count": sum(item["passed"] is True for item in results), "scenarios": results,
            "orders_enabled": False, "live_broker_verified": False}

def format_summary(result):
    """Human-readable, aggregate-only GitHub Actions audit summary."""
    lines = [
        "## Synthetic PAPER risk scenarios (offline only)",
        "",
        f"**Scenarios passed:** {result['passed_count']}/{result['scenario_count']}",
        "",
        "| Scenario | Audit status | Blockers |",
        "| --- | --- | ---: |",
    ]
    for item in result["scenarios"]:
        lines.append(
            f"| `{item['scenario']}` | {item['status']} | {item['blocker_count']} |"
        )
    lines.extend([
        "",
        "**Broker verification:** No. **Orders enabled:** No.",
        "These are synthetic checks, not certification of live PAPER positions.",
        "",
    ])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Offline-only PAPER scenario diagnostics")
    parser.add_argument("--output", help="Write redacted scenario outcomes to JSON")
    args = parser.parse_args()
    result = run_matrix()
    if args.output:
        Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with Path(summary_path).open("a", encoding="utf-8") as summary_file:
            summary_file.write(format_summary(result))
    print(json.dumps(result, sort_keys=True))

if __name__ == "__main__":
    main()
