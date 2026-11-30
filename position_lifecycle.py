"""Read-only lifecycle recommendations for existing Alpaca PAPER holdings.

No broker API calls and no order submission. The report deliberately does not
infer holding age or original 3R targets from incomplete broker snapshots.
"""
import json
import math
from datetime import datetime, timezone
from pathlib import Path

SOURCE = Path("docs/data/alpaca_paper.json")
DEST = Path("docs/data/position_lifecycle.json")


def number(value):
    try:
        x = float(value)
        return x if math.isfinite(x) else None
    except (ValueError, TypeError):
        return None


def evaluate(snapshot):
    equity = number(snapshot.get("equity"))
    budget = equity * 0.01 if equity is not None and equity > 0 else None
    coverage = {x.get("ticker"): x for x in snapshot.get("protective_coverage", [])}
    metadata = snapshot.get("entry_metadata_summary") or {}
    diagnostics = snapshot.get("execution_diagnostics") or {}
    slots_full = (number(diagnostics.get("occupied_position_slots")) is not None and
                  number(diagnostics.get("swing_position_capacity")) is not None and
                  number(diagnostics["occupied_position_slots"]) >= number(diagnostics["swing_position_capacity"]))
    results = []
    for position in snapshot.get("positions", []):
        ticker = position.get("ticker", "UNKNOWN")
        qty, entry, value = (number(position.get(k)) for k in ("shares", "entry", "market_value"))
        cov = coverage.get(ticker, {})
        stop = number(cov.get("suggested_stop"))
        valid = qty is not None and qty > 0 and entry is not None and entry > 0 and value is not None
        current = value / qty if valid else None
        risk = max(0, qty * (entry - stop)) if valid and stop is not None and stop > 0 else None
        risk_per_share = entry - stop if valid and stop is not None and 0 < stop < entry else None
        max_qty = math.floor((budget + 1e-9) / risk_per_share) if risk_per_share and budget is not None else None
        reduction = max(0, math.ceil(qty) - max_qty) if max_qty is not None else None
        visible = cov.get("protective_order_visible") is True
        findings = []
        if not visible:
            findings.append("missing_verified_protective_order")
        if risk is not None and budget is not None and risk > budget + 0.005:
            findings.append("entry_risk_above_budget")
        if current is not None and stop is not None and stop > 0 and current <= stop:
            findings.append("price_at_or_below_reference_stop")
        if stop is None or stop <= 0:
            findings.append("missing_reference_stop")
        original = metadata.get(ticker) or {}
        filled_at = original.get("entry_filled_at") if original.get("status") == "filled" else None
        original_stop = number(original.get("original_stop")) if filled_at else None
        original_target = number(original.get("original_3r_target")) if filled_at else None
        try:
            entered = datetime.fromisoformat(filled_at.replace("Z", "+00:00"))
            age_days = max(0, (datetime.now(timezone.utc) - entered).total_seconds() / 86400) if entered.tzinfo else None
        except (AttributeError, ValueError, TypeError):
            age_days = None
        if original_target is not None and current is not None and current >= original_target:
            findings.append("original_3r_target_reached_review_only")
        categories = []
        if any(flag in findings for flag in ("missing_verified_protective_order", "entry_risk_above_budget", "missing_reference_stop")):
            categories.append("risk_protection_review")
        if "price_at_or_below_reference_stop" in findings:
            categories.append("reference_stop_review")
        if "original_3r_target_reached_review_only" in findings:
            categories.append("profit_target_review")
        if slots_full:
            categories.append("capacity_occupancy_review")
        results.append({
            "ticker": ticker, "shares": qty, "current_price_estimate": round(current, 4) if current is not None else None,
            "reference_stop": stop, "protective_order_visible": visible,
            "entry_to_reference_stop_risk": round(risk, 2) if risk is not None else None,
            "risk_budget": round(budget, 2) if budget is not None else None,
            "illustrative_max_shares": max_qty, "illustrative_reduction": reduction,
            "flags": findings, "review_categories": categories,
            "capacity_occupied": bool(slots_full),
            "capacity_note": ("All available swing slots occupied; this is not an exit signal." if slots_full else "Capacity not fully occupied or unverified."),
            "review_required": bool(findings),
            "original_stop": original_stop, "original_3r_target": original_target,
            "entry_filled_at": filled_at, "holding_age_days": round(age_days, 2) if age_days is not None else None,
            "data_limitations": "Original entry metadata shown only after broker-confirmed fill; legacy positions may remain unknown. No automatic exit recommendation."
        })
    return {"generated_at": datetime.now(timezone.utc).isoformat(),
            "source_snapshot_at": snapshot.get("generated_at"),
            "mode": "PAPER_READ_ONLY", "positions": results,
            "review_count": sum(x["review_required"] for x in results),
            "capacity_full": bool(slots_full),
            "category_counts": {category: sum(category in item["review_categories"] for item in results)
                                for category in ("risk_protection_review", "reference_stop_review",
                                                 "profit_target_review", "capacity_occupancy_review")}}


def main():
    try:
        report = evaluate(json.loads(SOURCE.read_text()))
    except (OSError, ValueError, TypeError):
        report = {"generated_at": datetime.now(timezone.utc).isoformat(), "mode": "PAPER_READ_ONLY",
                  "error": "Broker snapshot unavailable; lifecycle recommendations withheld",
                  "positions": [], "review_count": 0}
    DEST.parent.mkdir(parents=True, exist_ok=True)
    DEST.write_text(json.dumps(report, indent=2) + "\n")
    print("Read-only position lifecycle:", report.get("review_count"), "positions requiring review; no orders changed")


if __name__ == "__main__":
    main()
