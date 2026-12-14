"""Validation-only historical replay. Alpaca market-data GET requests only."""
from collections import Counter
from datetime import datetime, time
from decimal import Decimal, ROUND_CEILING
import json
from zoneinfo import ZoneInfo

import pandas as pd

from alpaca_paper import trade_plan
from intraday_execute import api, evaluate_bars

SYMBOLS = ["AMC", "CIFR", "IONQ", "NU", "RGTI", "RIVN", "SOFI", "LCID", "DKNG", "UPST"]
EASTERN = ZoneInfo("America/New_York")


VARIANTS = {
    "old": (None, None),
    "pr19": (None, None),
    "stop100_rr100": (1.00, 1.00),
    "stop75_rr125": (0.75, 1.25),
    "stop65_rr125": (0.65, 1.25),
    "stop50_rr125": (0.50, 1.25),
    "stop50_rr160": (0.50, 1.60),
    "stop50_rr125_upside_only": (0.50, 1.25),
    "stop50_rr125_resistance_only": (0.50, 1.25),
    "stop50_rr125_no_ceiling": (0.50, 1.25),
    "stop75_rr125_no_ceiling": (0.75, 1.25),
}
FEE = 0.0015


def alternative(signal, baseline, stop_factor, ratio, variant):
    if not baseline or not signal.get("five_session_upside"):
        return None
    entry = Decimal(str(baseline["limit"]))
    distance = entry - Decimal(str(baseline["stop"]))
    stop = (entry - distance * Decimal(str(stop_factor))).quantize(Decimal(".01"))
    if not 0 < stop < entry:
        return None
    target = (entry + (entry - stop) * Decimal(str(ratio))).quantize(
        Decimal(".01"), rounding=ROUND_CEILING)
    ceiling = float("inf")
    if not variant.endswith(("resistance_only", "no_ceiling")):
        ceiling = float(entry) * (1 + signal["five_session_upside"])
    if (not variant.endswith(("upside_only", "no_ceiling"))
            and signal.get("prior_20d_high", 0) > float(entry)):
        ceiling = min(ceiling, signal["prior_20d_high"])
    if float(target) > ceiling:
        return None
    return {"limit": float(entry), "stop": float(stop), "target": float(target)}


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
    for index in range(65, len(bars) - 5):
        counts["evaluated"] += 1
        # Replay the actual intraday signal evaluator at the completed-session close.
        now = datetime.combine(days[index], time(16), EASTERN)
        signal = evaluate_bars(symbol, bars[max(0, index - 100):index + 1], now)
        if not signal or not signal["qualified"]:
            continue
        counts["qualified"] += 1
        baseline = trade_plan(signal, 10000, 10000)
        window = bars[index + 1:index + 6]
        for name, (stop_factor, ratio) in VARIANTS.items():
            if name == "old":
                plan = baseline
            elif name == "pr19":
                plan = trade_plan(signal, 10000, 10000, enforce_short_hold=True)
            else:
                plan = alternative(signal, baseline, stop_factor, ratio, name)
            if plan is None:
                continue
            counts[f"{name}_plans"] += 1
            entry = window[0]["o"]
            if not plan["stop"] < entry <= plan["limit"]:
                continue
            counts[f"{name}_fills"] += 1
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
                reason = "day5"
            counts[f"{name}_{reason}"] += 1
            counts[f"{name}_sessions"] += session
            pnl = exit_price * (1 - FEE) - entry * (1 + FEE)
            counts[f"{name}_r_sum"] += pnl / (plan["limit"] - plan["stop"])
            counts[f"{name}_positive"] += int(pnl > 0)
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
    if not totals["old_plans"]:
        raise RuntimeError("No baseline plans evaluated")


if __name__ == "__main__":
    main()
