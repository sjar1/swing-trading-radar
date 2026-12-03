"""Publish bounded, credential-free intraday activity; never reuse stale PAPER orders."""
import json
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path("docs/data")
MAX_SIGNAL_AGE_SECONDS = 20 * 60
MAX_ORDER_SIGNAL_SKEW_SECONDS = 5 * 60


def read(name, default, directory=DATA_DIR):
    try:
        return json.loads((directory / name).read_text())
    except (OSError, ValueError):
        return default


def parse_timestamp(value):
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp if stamp.tzinfo is not None else None
    except (AttributeError, TypeError, ValueError, OverflowError):
        return None


def build_entry(signals, paper, now=None, history=None):
    now = now or datetime.now(timezone.utc)
    signal_stamp = parse_timestamp(signals.get("generated_at"))
    fresh_signal = bool(signal_stamp and 0 <= (now - signal_stamp).total_seconds() <= MAX_SIGNAL_AGE_SECONDS)
    rows = signals.get("signals", []) if fresh_signal else []
    if not isinstance(rows, list):
        rows = []
    rows = [r for r in rows if isinstance(r, dict)]
    qualified = [r.get("ticker") for r in rows if r.get("qualified")]
    def rejection_key(item):
        try:
            rvol = float(item.get("rvol", 0))
        except (ValueError, TypeError):
            rvol = 0
        return (len(item.get("rejection_reasons") or []), abs(rvol - 1.2))
    rejected = sorted((r for r in rows if not r.get("qualified")), key=rejection_key)[:10]
    paper_stamp = parse_timestamp(paper.get("generated_at"))
    paper_fresh = bool(
        fresh_signal and paper_stamp and
        0 <= (now - paper_stamp).total_seconds() <= MAX_SIGNAL_AGE_SECONDS and
        0 <= (paper_stamp - signal_stamp).total_seconds() <= MAX_ORDER_SIGNAL_SKEW_SECONDS and
        paper.get("scan_type") == "intraday"
    )
    orders = paper.get("orders_submitted_this_run", []) if paper_fresh else []
    if not isinstance(orders, list):
        orders = []
    # A prior scan may still be inside the freshness window. Never count the
    # same broker snapshot as newly submitted orders in multiple history rows.
    seen = any(isinstance(row, dict) and row.get("paper_generated_at") == paper.get("generated_at")
               for row in (history or [])) if paper_fresh else False
    if seen:
        orders = []
    # The dashboard is public: do not publish raw order/client IDs or broker payloads.
    orders = [{"ticker": o.get("ticker"), "qty": o.get("qty")}
              for o in orders if isinstance(o, dict) and isinstance(o.get("ticker"), str)]
    return {
        "timestamp": now.isoformat(),
        "signal_generated_at": signals.get("generated_at") if fresh_signal else None,
        "paper_generated_at": paper.get("generated_at") if paper_fresh and not seen else None,
        "signal_fresh": fresh_signal,
        "paper_fresh": paper_fresh,
        "evaluated": len(rows),
        "qualified": qualified,
        "closest": [
            {"ticker": r.get("ticker"), "price": r.get("price"),
             "rvol": r.get("rvol"), "failed": r.get("rejection_reasons", [])}
            for r in rejected
        ],
        "orders_submitted": orders,
        "reason": ("Signal snapshot stale or unavailable; no current order evidence"
                   if not fresh_signal else
                   "Qualified stocks found; PAPER execution not confirmed in this scan"
                   if qualified and not orders else
                   "Paper orders submitted" if orders else "No stocks passed all entry filters")
    }


def main():
    signals = read("intraday_signals.json", {})
    paper = read("alpaca_paper.json", {})
    history = read("trading_activity.json", [])
    if not isinstance(history, list):
        history = []
    entry = build_entry(signals if isinstance(signals, dict) else {},
                        paper if isinstance(paper, dict) else {}, history=history)
    history.append(entry)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "trading_activity.json").write_text(json.dumps(history[-500:], indent=2) + "\n")
    print("Activity recorded:", entry["evaluated"], "evaluated,",
          len(entry["qualified"]), "qualified,", len(entry["orders_submitted"]),
          "fresh PAPER orders; signal_fresh=", entry["signal_fresh"],
          "paper_fresh=", entry["paper_fresh"])


if __name__ == "__main__":
    main()
