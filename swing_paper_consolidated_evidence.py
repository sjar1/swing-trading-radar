"""Offline-only consolidated portfolio evidence report. No network or orders."""
import argparse
import json
import os
from pathlib import Path
from swing_options_paper_portfolio_reconciliation import reconcile_portfolio, summarize_reconciliation
from swing_options_stop_coverage import stop_coverage_diagnostic

def build_report(snapshot):
    if not isinstance(snapshot, dict):
        return {"status": "BLOCKED", "blocker_count": 1, "blockers": ["invalid_snapshot"], "evidence_source": "invalid_snapshot", "live_broker_verified": False, "risk_certified": False, "orders_enabled": False, "execution_ready": False}
    account = snapshot.get("account")
    positions = snapshot.get("positions")
    orders = snapshot.get("orders")
    evidence = snapshot.get("evidence", {})
    if not isinstance(evidence, dict):
        evidence = {}
    result = reconcile_portfolio(
        account, positions, orders,
        inventory_complete=evidence.get("inventory_complete") is True,
        nested_orders_verified=evidence.get("nested_orders_verified") is True,
        price_units_verified=evidence.get("price_units_verified") is True,
        exit_protection_verified=evidence.get("exit_protection_verified") is True,
    )
    summary = summarize_reconciliation(result)
    summary["evidence_source"] = "offline_snapshot" if snapshot else "no_snapshot"
    if not snapshot:
        summary["blockers"] = sorted(set(summary["blockers"] + ["no_broker_snapshot_provided"]))
    summary["live_broker_verified"] = False
    summary["risk_certified"] = False
    if isinstance(positions, list) and isinstance(orders, list):
        try:
            coverage = stop_coverage_diagnostic(positions, orders)
            summary["stop_coverage"] = coverage
            if any(coverage[k] for k in (
                "equity_positions_partially_stop_covered_count",
                "equity_positions_without_stop_count",
                "equity_positions_oversubscribed_stop_count",
                "positions_stop_coverage_ambiguous_count",
            )):
                summary["blockers"] = sorted(set(summary["blockers"] + ["stop_coverage_gap"]))
        except (ValueError, TypeError):
            summary["blockers"] = sorted(set(summary["blockers"] + ["invalid_stop_inventory"]))
    else:
        summary["blockers"] = sorted(set(summary["blockers"] + ["invalid_stop_inventory"]))
    summary["blocker_count"] = len(summary["blockers"])
    if summary["blockers"]:
        summary["status"] = "BLOCKED"
    # Offline evidence never proves current broker state or grants execution.
    summary["live_broker_verified"] = False
    summary["risk_certified"] = False
    summary["orders_enabled"] = False
    summary["execution_ready"] = False
    return summary

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", help="Local JSON snapshot; no broker connection")
    parser.add_argument("--output", default="risk-evidence.json")
    args = parser.parse_args()
    snapshot = json.loads(Path(args.snapshot).read_text()) if args.snapshot else {}
    report = build_report(snapshot)
    Path(args.output).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": report["status"], "blocker_count": report["blocker_count"], "orders_enabled": False, "live_broker_verified": False}, sort_keys=True))
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        markdown = (
            "## PAPER risk evidence (offline only)\n\n"
            f"**Audit status:** {report['status']}\n\n"
            f"**Evidence source:** {report.get('evidence_source', 'invalid_snapshot')}\n\n"
            f"**Blockers:** {report['blocker_count']}\n\n"
            "**Live broker state verified:** No\n\n"
            "**Orders enabled:** No\n\n"
            "A successful workflow indicates tests and artifact generation passed, "
            "not that portfolio risk or protective stops are certified.\n"
        )
        Path(summary_path).open("a", encoding="utf-8").write(markdown)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
