"""Read-only risk alert summary from the latest Alpaca PAPER snapshot."""
from swing_risk_limit import TRADE_RISK_FRACTION
import json
import math
from datetime import datetime, timezone
from pathlib import Path

DATA = Path("docs/data")
SNAPSHOT = DATA / "alpaca_paper.json"
OUTPUT = DATA / "risk_alerts.json"


def evaluate(snapshot, now=None):
    now = now or datetime.now(timezone.utc)
    issues = []
    timestamp = snapshot.get("generated_at")
    try:
        captured = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        age_minutes = (now - captured).total_seconds() / 60
        if captured.tzinfo is None:
            raise ValueError("Naive timestamp")
        if age_minutes > 45 or age_minutes < -5:
            issues.append({"type": "stale_snapshot", "severity": "warning", "message": "Broker snapshot outside freshness window"})
    except (AttributeError, TypeError, ValueError):
        issues.append({"type": "invalid_timestamp", "severity": "warning", "message": "Broker snapshot timestamp missing or invalid"})
    equity = float(snapshot.get("equity") or 0)
    budget = equity * float(TRADE_RISK_FRACTION)
    coverage = {item["ticker"]: item for item in snapshot.get("protective_coverage", []) if item.get("ticker")}
    for position in snapshot.get("positions", []):
        ticker = position.get("ticker", "UNKNOWN")
        item = coverage.get(ticker, {})
        if item.get("protective_order_visible") is not True:
            issues.append({"type": "missing_protection", "severity": "warning", "ticker": ticker, "message": "No verified protective sell order"})
        try:
            qty = float(position["shares"])
            entry = float(position["entry"])
            stop = float(item["suggested_stop"])
            if not all(math.isfinite(x) for x in (qty, entry, stop)) or qty <= 0 or entry <= 0 or stop <= 0:
                raise ValueError("Invalid position or reference stop")
            entry_risk = max(0, qty * (entry - stop))
            if entry_risk > budget + 0.005:
                issues.append({"type": "entry_risk_breach", "severity": "warning", "ticker": ticker, "entry_risk": round(entry_risk, 2), "budget": round(budget, 2), "message": f"Entry-to-reference-stop estimate exceeds {TRADE_RISK_FRACTION:.1%} equity"})
        except (KeyError, TypeError, ValueError):
            issues.append({"type": "missing_risk_data", "severity": "warning", "ticker": ticker, "message": "Unable to evaluate entry risk"})
    return {"generated_at": now.isoformat(), "source_snapshot_at": timestamp, "mode": "PAPER_READ_ONLY", "alert_count": len(issues), "alerts": issues}


def main():
    if not SNAPSHOT.exists():
        report = {"generated_at": datetime.now(timezone.utc).isoformat(), "mode": "PAPER_READ_ONLY", "alert_count": 1, "alerts": [{"type": "missing_snapshot", "severity": "warning", "message": "Broker snapshot missing"}]}
    else:
        try:
            report = evaluate(json.loads(SNAPSHOT.read_text()))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            report = {"generated_at": datetime.now(timezone.utc).isoformat(), "mode": "PAPER_READ_ONLY", "alert_count": 1, "alerts": [{"type": "unreadable_snapshot", "severity": "warning", "message": "Broker snapshot unreadable"}]}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=2) + "\n")
    for issue in report["alerts"]:
        print("::warning title=Trading Radar Risk Alert::" + issue.get("ticker", "Account") + ": " + issue["message"])
    print("Risk alerts:", report["alert_count"], "| No orders submitted or modified")


if __name__ == "__main__":
    main()
