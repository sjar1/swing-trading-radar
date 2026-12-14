"""Validation-only historical replay. Alpaca market-data GET requests only."""
from collections import Counter
from datetime import datetime, time
import json
from zoneinfo import ZoneInfo

import pandas as pd

from alpaca_paper import trade_plan
from intraday_execute import api, evaluate_bars

SYMBOLS = ["AMC", "CIFR", "IONQ", "NU", "RGTI", "RIVN", "SOFI", "LCID", "DKNG", "UPST"]
EASTERN = ZoneInfo("America/New_York")


FEE = 0.0015


def replay(symbol):
    params = {"timeframe": "1Day", "feed": "iex", "adjustment": "split",
              "start": "2025-09-01T00:00:00Z", "end": "2026-12-13T00:00:00Z",
              "limit": 1000}
    bars = []
    while True:
        response = api(f"/v2/stocks/{symbol}/bars", params)
        bars.extend(response.get("bars") or [])
        token = response.get("next_page_token")
        if not token:
            break
        params["page_token"] = token
    if len(bars) < 100:
        raise RuntimeError(f"{symbol}: insufficient daily bars ({len(bars)})")
    days = [pd.Timestamp(bar["t"]).tz_convert(EASTERN).date() for bar in bars]
    if days != sorted(set(days)):
        raise RuntimeError(f"{symbol}: duplicate or unordered daily bars")
    counts = Counter()
    for index in range(65, len(bars) - 20):
        counts["evaluated"] += 1
        # Replay the actual intraday signal evaluator at the completed-session close.
        now = datetime.combine(days[index], time(16), EASTERN)
        signal = evaluate_bars(symbol, bars[max(0, index - 100):index + 1], now)
        if not signal or not signal["qualified"]:
            continue
        counts["qualified"] += 1
        plan = trade_plan(signal, 10000, 10000)
        if plan is None:
            continue
        counts["entry_plans"] += 1
        entry = bars[index + 1]["o"]
        if not plan["stop"] < entry <= plan["limit"]:
            continue
        counts["fills"] += 1
        for horizon in (3, 5, 10, 20):
            window = bars[index + 1:index + 1 + horizon]
            for session, bar in enumerate(window, start=1):
                if bar["l"] <= plan["stop"]:
                    exit_price = min(plan["stop"], bar["o"])
                    reason = "stop"
                    break
                if bar["h"] >= plan["target"]:
                    exit_price = plan["target"]
                    reason = "target"
                    break
            else:
                exit_price = window[-1]["c"]
                reason = "time"
            pnl = exit_price * (1 - FEE) - entry * (1 + FEE)
            counts[f"d{horizon}_{reason}"] += 1
            counts[f"d{horizon}_sessions"] += session
            counts[f"d{horizon}_positive"] += int(pnl > 0)
            counts[f"d{horizon}_r_sum"] += pnl / (plan["limit"] - plan["stop"])
    return {"ticker": symbol, "bars": len(bars), "from": str(days[0]),
            "to": str(days[-1]), **counts}


def main():
    totals = Counter()
    for symbol in SYMBOLS:
        row = replay(symbol)
        totals.update({k: v for k, v in row.items()
                       if k not in {"ticker", "bars", "from", "to"}})
        print("REPLAY", json.dumps(row), flush=True)
    print("REPLAY TOTALS", json.dumps(totals), flush=True)
    if not totals["entry_plans"]:
        raise RuntimeError("No baseline plans evaluated")


if __name__ == "__main__":
    main()
