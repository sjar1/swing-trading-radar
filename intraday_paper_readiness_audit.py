"""Offline, read-only verification of published Alpaca PAPER intraday readiness.

This does not access the broker or submit orders. Published JSON may be stale.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

EXPECTED_REWARD_RISK = 3.0
EXPECTED_MAX_POSITIONS = 10
EXPECTED_STARTING_CAPITAL = 5000.0


def audit(config, paper, signals, *, now=None):
    now = now or datetime.now(timezone.utc)
    findings = []
    def check(name, passed, detail):
        findings.append({"check": name, "passed": bool(passed), "detail": detail})
    check("paper_only_endpoint", config.get("BASE") == "https://paper-api.alpaca.markets",
          "Execution endpoint must be PAPER, never live")
    check("reward_risk_3_to_1", config.get("NEW_ENTRY_REWARD_RISK") == EXPECTED_REWARD_RISK,
          "New-order bracket target must use 3:1 reward-to-risk")
    check("position_cap_10", config.get("MAX_OPEN_POSITIONS") == EXPECTED_MAX_POSITIONS,
          "Maximum ten open positions")
    check("risk_per_trade_1pct", config.get("MAX_TRADE_RISK") == 0.01,
          "Per-trade planned risk is 1% of equity")
    check("total_risk_6pct", config.get("MAX_TOTAL_OPEN_RISK") == 0.06,
          "Aggregate planned risk ceiling is 6% of equity")
    check("published_paper_mode", paper.get("mode") == "ALPACA_PAPER_ONLY",
          "Published snapshot must explicitly identify PAPER")
    for name, data in (("paper", paper), ("signals", signals)):
        try:
            stamp = datetime.fromisoformat(data["generated_at"].replace("Z", "+00:00"))
            age = (now - stamp).total_seconds()
            fresh = stamp.tzinfo is not None and 0 <= age <= 1800
        except (KeyError, ValueError, TypeError):
            fresh = False
        check(name + "_fresh_30m", fresh, "Published snapshot must be no more than 30 minutes old")
    check("execution_diagnostics_present", isinstance(paper.get("execution_diagnostics"), dict),
          "Published paper state must include rejection and execution diagnostics")
    check("paper_order_protection_certified", False,
          "Offline published JSON cannot certify current broker stops or order state")
    return {"mode": "READ_ONLY_OFFLINE", "starting_capital_reference": EXPECTED_STARTING_CAPITAL,
            "status": "PASS" if all(f["passed"] for f in findings) else "REVIEW_REQUIRED",
            "execution_ready": False, "orders_submitted": 0, "findings": findings}


def main():
    import alpaca_paper
    data = Path("docs/data")
    result = audit({
        "BASE": alpaca_paper.BASE,
        "NEW_ENTRY_REWARD_RISK": alpaca_paper.NEW_ENTRY_REWARD_RISK,
        "MAX_OPEN_POSITIONS": alpaca_paper.MAX_OPEN_POSITIONS,
        "MAX_TRADE_RISK": alpaca_paper.MAX_TRADE_RISK,
        "MAX_TOTAL_OPEN_RISK": alpaca_paper.MAX_TOTAL_OPEN_RISK,
    }, json.loads((data / "alpaca_paper.json").read_text()),
       json.loads((data / "signals.json").read_text()))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
