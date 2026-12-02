"""Read-only short-hold exit planner. NEVER places, cancels, or replaces orders.

A plan is an advisory review, not permission to sell. Broker order identity,
quantity and protective bracket linkage must be rechecked before any future
execution feature can be considered.
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from position_lifecycle import evaluate as lifecycle_evaluate

SOURCE = Path("docs/data/alpaca_paper.json")
DEST = Path("docs/data/short_hold_exit_plan.json")


def plan(snapshot, now=None):
    now = now or datetime.now(timezone.utc)
    lifecycle = lifecycle_evaluate(snapshot, now=now)
    rows = []
    for item in lifecycle["positions"]:
        sessions = item.get("holding_sessions_estimate")
        flags = item.get("flags", [])
        if sessions is None:
            status = "UNKNOWN_ENTRY_DATE_NO_EXIT"
        elif sessions >= 7:
            status = "REVIEW_7_PLUS_SESSIONS"
        elif sessions >= 2:
            status = "REVIEW_2_TO_6_SESSIONS"
        else:
            status = "HOLD_MONITOR"
        rows.append({
            "ticker": item["ticker"],
            "shares_snapshot": item.get("shares"),
            "holding_sessions_estimate": sessions,
            "status": status,
            "risk_flags": flags,
            "action": "READ_ONLY_REVIEW",
            "order_submitted": False,
            "order_cancelled": False,
            "broker_reconciliation_required": True,
            "note": "No sell authorized; reconcile fresh positions, partial fills, active take-profit and held stop siblings before any future execution.",
        })
    return {
        "generated_at": now.isoformat(),
        "source_snapshot_at": snapshot.get("generated_at"),
        "mode": "PAPER_READ_ONLY",
        "orders_submitted": 0,
        "orders_cancelled": 0,
        "review_count": sum(r["status"].startswith("REVIEW") for r in rows),
        "positions": rows,
    }


def main():
    try:
        report = plan(json.loads(SOURCE.read_text()))
    except (OSError, ValueError, TypeError):
        report = {"generated_at": datetime.now(timezone.utc).isoformat(),
                  "mode": "PAPER_READ_ONLY", "orders_submitted": 0,
                  "orders_cancelled": 0, "positions": [],
                  "error": "Broker snapshot unavailable; no exit recommendations"}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2) + "\n")
    print("Short-hold exit planner: read-only; no broker orders modified")


if __name__ == "__main__":
    main()
