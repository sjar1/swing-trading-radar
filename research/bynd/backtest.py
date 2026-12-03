#!/usr/bin/env python3
"""Isolated BYND intraday research: market data and offline evaluation, never orders."""
import argparse
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

NY = "America/New_York"
TARGETS = ((5, .01), (15, .02), (30, .03))


def fetch_bars(symbol, days, feed):
    key = os.getenv("APCA_API_KEY_ID") or os.getenv("ALPACA_API_KEY")
    secret = os.getenv("APCA_API_SECRET_KEY") or os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise RuntimeError("Alpaca market-data credentials missing")
    if days < 1:
        raise ValueError("days must be positive")
    # 'days' is a calendar-day lookback; the output reports actual trading sessions.
    end = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=20)
    start = end - dt.timedelta(days=days)
    bars, token, pages = [], None, 0
    while True:
        params = {"symbols": symbol, "timeframe": "1Min", "start": start.isoformat(),
                  "end": end.isoformat(), "limit": 10000, "adjustment": "all",
                  "feed": feed, "sort": "asc"}
        if token:
            params["page_token"] = token
        url = "https://data.alpaca.markets/v2/stocks/bars?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(
            url, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        with urllib.request.urlopen(req, timeout=40) as response:
            payload = json.load(response)
        bars.extend(payload.get("bars", {}).get(symbol, []))
        next_token = payload.get("next_page_token")
        pages += 1
        if not next_token:
            break
        if next_token == token or pages >= 200:
            raise RuntimeError("Historical bars pagination stalled or exceeded 200 pages")
        token = next_token
    if not bars:
        raise RuntimeError("No historical bars; verify feed entitlement and date range")
    frame = pd.DataFrame(bars).rename(columns={
        "t": "timestamp", "o": "open", "h": "high", "l": "low",
        "c": "close", "v": "volume"})
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.sort_values("timestamp").drop_duplicates("timestamp").set_index("timestamp")
    local = frame.index.tz_convert(NY)
    minutes = local.hour * 60 + local.minute
    frame = frame[(minutes >= 570) & (minutes < 960)].copy()
    if frame.empty:
        raise RuntimeError("No regular-session candles in the requested range")
    return frame


def data_quality(df):
    days = pd.Index(df.index.tz_convert(NY).date)
    stamp = df.index.to_series()
    within = pd.Series(days, index=df.index).eq(pd.Series(days, index=df.index).shift())
    missing = (stamp.diff()[within] / pd.Timedelta(minutes=1) - 1).clip(lower=0).fillna(0)
    daily = pd.Series(1, index=df.index).groupby(days).sum()
    numeric = df[["open", "high", "low", "close", "volume"]]
    invalid = (numeric.isna().any(axis=1) |
               (numeric[["open", "high", "low", "close"]] <= 0).any(axis=1) |
               (numeric["volume"] < 0) |
               (df["high"] < df["low"]) |
               (df["high"] < df[["open", "close"]].max(axis=1)) |
               (df["low"] > df[["open", "close"]].min(axis=1)))
    expected_regular_minutes = 390 * len(daily)
    return {"sessions": int(len(daily)), "bars": int(len(df)),
            "observed_bar_coverage_vs_full_sessions": round(len(df) / expected_regular_minutes, 4),
            "bars_per_session_min": int(daily.min()),
            "bars_per_session_median": float(daily.median()),
            "bars_per_session_max": int(daily.max()),
            "missing_minutes_inside_sessions": int(missing.sum()),
            "invalid_ohlcv_bars": int(invalid.sum()),
            "duplicate_timestamps": int(df.index.duplicated().sum()),
            "note": "Missing-minute counts exclude session edges; early closures and halts need calendar review."}


def build_features(df):
    x = df.sort_index().copy()
    if x.index.tz is None:
        raise ValueError("Timestamp index must be timezone-aware")
    day = pd.Series(x.index.tz_convert(NY).date, index=x.index)
    x["day"] = day
    # Segment every discontinuity, including missing intra-session candles. This
    # prevents rolling features and forward targets from silently bridging gaps.
    gap = x.index.to_series().diff().ne(pd.Timedelta(minutes=1))
    segment = (gap | day.ne(day.shift())).cumsum()
    x["segment"] = segment
    by = x.groupby("segment")
    x["minute"] = x.groupby("day").cumcount()
    x["ret5"] = by["close"].pct_change(5)
    x["sma20"] = by["close"].transform(lambda v: v.rolling(20).mean())
    x["sma50"] = by["close"].transform(lambda v: v.rolling(50).mean())
    x["vol_ratio"] = x["volume"] / by["volume"].transform(
        lambda v: v.shift(1).rolling(20).mean()).replace(0, np.nan)
    x["breakout20"] = x["close"] > by["high"].transform(
        lambda v: v.shift(1).rolling(20).max())
    x["ema12"] = by["close"].transform(lambda v: v.ewm(span=12, adjust=False).mean())
    x["ema26"] = by["close"].transform(lambda v: v.ewm(span=26, adjust=False).mean())
    macd = x["ema12"] - x["ema26"]
    x["macd_hist"] = macd - macd.groupby(segment).transform(
        lambda v: v.ewm(span=9, adjust=False).mean())
    x["bb_width"] = 4 * by["close"].transform(
        lambda v: v.rolling(20).std()) / x["sma20"]
    x["bb_tight"] = x["bb_width"] < x.groupby("segment")["bb_width"].transform(
        lambda v: v.shift(1).rolling(50).quantile(.25))
    x["signal"] = (x["breakout20"] & (x["vol_ratio"] >= 2) &
                   (x["close"] > x["sma20"]) & (x["sma20"] > x["sma50"]) &
                   (x["macd_hist"] > 0))
    # Shift within each continuous segment, and require an exact future endpoint.
    for horizon, threshold in TARGETS:
        future = pd.concat(
            [x.groupby("segment")["high"].shift(-k) for k in range(1, horizon + 1)],
            axis=1)
        endpoint = x.groupby("segment").cumcount(ascending=False) >= horizon
        future_high = future.max(axis=1)
        x[f"jump_{horizon}m"] = (future_high / x["close"] - 1 >= threshold).where(
            endpoint).astype(float)
        future_closes = pd.concat(
            [x.groupby("segment")["close"].shift(-k) for k in range(1, horizon + 1)],
            axis=1)
        x[f"future_close_max_{horizon}m"] = future_closes.max(axis=1).where(endpoint)
        x[f"jump_close_{horizon}m"] = (future_closes.max(axis=1) / x["close"] - 1 >= threshold).where(
            endpoint).astype(float)
    return x


def _stats(part, horizon, cooldown, execution_cost_bps=0):
    label = f"jump_{horizon}m"
    valid = part.dropna(subset=[label, "vol_ratio", "sma50", "macd_hist"])
    candidates = valid[valid["signal"]].copy()
    # Avoid counting overlapping signals from the same move as independent hits.
    chosen = []
    last_by_day = {}
    for ts, r in candidates.iterrows():
        day = r["day"]
        if day not in last_by_day or ts - last_by_day[day] >= pd.Timedelta(minutes=cooldown):
            chosen.append(ts)
            last_by_day[day] = ts
    signals = valid.loc[chosen]
    hits = int(signals[label].sum())
    close_hits = int(signals[f"jump_close_{horizon}m"].sum())
    # A cost-adjusted threshold is a stress proxy, not a trade fill simulation.
    threshold = dict(TARGETS)[horizon] + execution_cost_bps / 10000
    stress_hits = int((signals[f"future_close_max_{horizon}m"] / signals["close"] - 1 >= threshold).sum())
    n = int(len(signals))
    baseline = float(valid[label].mean()) if len(valid) else None
    hit_rate = hits / n if n else None
    days_with_signals = int(signals["day"].nunique()) if n else 0
    max_signals_on_one_day = int(signals.groupby("day").size().max()) if n else 0
    # Wilson 95% interval; a small signal count should never look precise.
    if n:
        z = 1.96
        denom = 1 + z * z / n
        center = (hit_rate + z * z / (2 * n)) / denom
        half = z * ((hit_rate * (1 - hit_rate) / n + z * z / (4 * n * n)) ** .5) / denom
        interval = [round(max(0, center - half), 4), round(min(1, center + half), 4)]
    else:
        interval = None
    return {"eligible_bars": int(len(valid)), "raw_candidate_signals": int(len(candidates)),
            "signals": n, "hits": hits, "false_positives": n - hits,
            "close_confirmed_hits": close_hits,
            "cost_stressed_close_hits": stress_hits,
            "cost_stressed_close_hit_rate": round(stress_hits / n, 4) if n else None,
            "high_only_hits": hits - close_hits,
            "close_confirmed_hit_rate": round(close_hits / n, 4) if n else None,
            "hit_rate": round(hit_rate, 4) if hit_rate is not None else None,
            "baseline_rate": round(baseline, 4) if baseline is not None else None,
            "lift_vs_eligible_bar_baseline": round(hit_rate / baseline, 3) if hit_rate is not None and baseline else None,
            "small_sample_warning": n < 30,
            "days_with_signals": days_with_signals,
            "max_signals_on_one_day": max_signals_on_one_day,
            "wilson_95pct_hit_rate_interval": interval,
            "cooldown_minutes": cooldown}



def recent_price_context(df, lookback=20):
    """Descriptive intraday levels from completed candles, never a forecast."""
    if df.empty:
        return {"status": "no_bars"}
    x = df.sort_index()
    last = x.iloc[-1]
    day = x.index[-1].tz_convert(NY).date()
    session = x[x.index.tz_convert(NY).date == day]
    window = session.tail(lookback)
    prior = session.iloc[:-1].tail(lookback)
    price = float(last["close"])
    support = float(prior["low"].min()) if len(prior) else None
    resistance = float(prior["high"].max()) if len(prior) else None
    return {
        "status": "descriptive_only",
        "as_of": str(x.index[-1]),
        "session_day": str(day),
        "last_observed_close": round(price, 4),
        "session_high": round(float(session["high"].max()), 4),
        "session_low": round(float(session["low"].min()), 4),
        "prior_candle_support_proxy": round(support, 4) if support is not None else None,
        "prior_candle_resistance_proxy": round(resistance, 4) if resistance is not None else None,
        "distance_to_resistance_pct": round((resistance / price - 1) * 100, 2) if resistance is not None else None,
        "distance_to_support_pct": round((price / support - 1) * 100, 2) if support else None,
        "bars_in_window": len(window),
        "note": "Historical price extrema are descriptive proxies, not validated support/resistance or future predictions.",
    }



def recent_momentum_context(df):
    """Backward-looking momentum and volume, never a probability forecast."""
    if df.empty:
        return {"status": "no_bars"}
    x = df.sort_index()
    day = x.index[-1].tz_convert(NY).date()
    session = x[x.index.tz_convert(NY).date == day]
    if len(session) < 25:
        return {"status": "insufficient_session_bars", "bars": len(session)}
    recent_index = session.index[-25:]
    if not recent_index.to_series().diff().iloc[1:].eq(pd.Timedelta(minutes=1)).all():
        return {"status": "noncontiguous_recent_window", "bars": len(session),
                "note": "Missing minutes prevent a valid five-minute momentum comparison."}
    latest = session.iloc[-1]
    previous = session.iloc[-6]
    last20 = session.iloc[-25:-5]
    avg_volume = float(last20["volume"].mean())
    recent_volume = float(session.iloc[-5:]["volume"].mean())
    change5 = (float(latest["close"]) / float(previous["close"]) - 1) * 100
    ratio = recent_volume / avg_volume if avg_volume > 0 else None
    return {
        "status": "descriptive_only",
        "as_of": str(session.index[-1]),
        "five_bar_close_change_pct": round(change5, 3),
        "recent_5bar_avg_volume": round(recent_volume, 2),
        "prior_20bar_avg_volume": round(avg_volume, 2),
        "recent_volume_ratio": round(ratio, 3) if ratio is not None else None,
        "momentum_direction": "up" if change5 > 0 else "down" if change5 < 0 else "flat",
        "note": "Backward-looking observations only; five-minute comparison requires contiguous candles and does not predict future moves.",
    }



def personal_market_snapshot(bars):
    """Single read-only view; do not infer calibrated prediction probabilities."""
    price = recent_price_context(bars)
    momentum = recent_momentum_context(bars)
    if price["status"] == "no_bars":
        return {"status": "no_bars", "price": price, "momentum": momentum}
    status = "complete" if momentum["status"] == "descriptive_only" else "partial"
    return {
        "status": status,
        "as_of": price["as_of"],
        "price": price,
        "momentum": momentum,
        "interpretation": (
            "Observed price extrema and volume/momentum describe recent activity only. "
            "They do not estimate the probability of a breakout, predict its timing, "
            "or imply a buy or sell decision."
        ),
    }


def evaluate(df, execution_cost_bps=0):
    days = sorted(df["day"].unique())
    if len(days) < 12:
        raise RuntimeError("Need at least 12 trading sessions for chronological evaluation")
    cut = days[int(len(days) * .7)]
    result = {"sessions": len(days), "train_sessions": sum(d < cut for d in days),
              "test_sessions": sum(d >= cut for d in days), "cutoff_day": str(cut),
              "note": ("Fixed exploratory rules; test holdout is not a calibrated probability. "
                       "High-only hits are intrabar touches without a close at target; "
                       "close-confirmed hits are more conservative but still not executable "
                       "fill estimates. Account for spread, slippage, halts and overlap."),
              "horizons": {}}
    for horizon, _ in TARGETS:
        for name, part in (("train", df[df["day"] < cut]), ("test", df[df["day"] >= cut])):
            result["horizons"][f"{horizon}m_{name}"] = _stats(part, horizon, horizon, execution_cost_bps)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="BYND", choices=["BYND"],
                        help="Research is deliberately limited to BYND")
    parser.add_argument("--days", type=int, default=90,
                        help="Calendar-day lookback; ~90 days may contain ~60 sessions")
    parser.add_argument("--feed", choices=["iex", "sip"], default="iex")
    parser.add_argument("--execution-cost-bps", type=float, default=0,
                        help="Research-only round-trip cost stress, in basis points")
    parser.add_argument("--output", default="research/bynd/results")
    args = parser.parse_args()
    if not 0 <= args.execution_cost_bps <= 1000:
        raise ValueError("execution-cost-bps must be between 0 and 1000")
    bars = fetch_bars(args.symbol, args.days, args.feed)
    quality = data_quality(bars)
    if quality["invalid_ohlcv_bars"] or quality["duplicate_timestamps"]:
        raise RuntimeError("Data quality check failed: " + json.dumps(quality))
    df = build_features(bars)
    result = evaluate(df, args.execution_cost_bps)
    # Keep denominator visible: scenario hit counts alone can be misleading.
    test_days = sorted(df["day"].unique())
    holdout = df[df["day"] >= test_days[int(len(test_days) * .7)]]
    result["cost_sensitivity"] = {}
    for bps in (0, 10, 25, 50, 100):
        result["cost_sensitivity"][str(bps)] = {}
        for horizon, _ in TARGETS:
            stats = _stats(holdout, horizon, horizon, bps)
            result["cost_sensitivity"][str(bps)][f"{horizon}m_test"] = {
                "signals": stats["signals"],
                "close_confirmed_hits_after_cost": stats["cost_stressed_close_hits"],
                "hit_rate_after_cost": stats["cost_stressed_close_hit_rate"],
            }
    # Personal-use interpretation: diagnostics, not trade recommendations.
    result["personal_research_summary"] = {
        "purpose": "BYND price-movement research only; no orders or account integration",
        "targets": {
            f"{horizon}m": {
                "upside_move_pct": round(threshold * 100, 2),
                "holdout_signals": result["horizons"][f"{horizon}m_test"]["signals"],
                "holdout_close_confirmed_hit_rate": result["horizons"][f"{horizon}m_test"]["close_confirmed_hit_rate"],
                "days_with_signals": result["horizons"][f"{horizon}m_test"]["days_with_signals"],
                "small_sample_warning": result["horizons"][f"{horizon}m_test"]["small_sample_warning"],
            }
            for horizon, threshold in TARGETS
        },
        "interpretation": ("Observed historical hit rates are not calibrated probabilities "
                           "of future price moves. Price levels and future predictions "
                           "require separately validated current-market observations."),
    }
    result["recent_price_context"] = recent_price_context(bars)
    result["recent_momentum_context"] = recent_momentum_context(bars)
    result["personal_market_snapshot"] = personal_market_snapshot(bars)
    result["execution_cost_stress"] = {
        "round_trip_bps": args.execution_cost_bps,
        "note": ("Sensitivity proxy only: a target reached by the high or close does not "
                 "establish fillability or net profitability. No simulated orders.")
    }
    eligible = sum(v["eligible_bars"] for v in result["horizons"].values())
    holdout_counts = [result["horizons"][f"{horizon}m_test"]["signals"] for horizon, _ in TARGETS]
    result["research_readiness"] = {
        "status": ("insufficient_contiguous_bars" if eligible == 0 else
                   "insufficient_holdout_signals" if min(holdout_counts) < 30 else
                   "exploratory_only"),
        "minimum_holdout_signals_per_horizon": min(holdout_counts),
        "minimum_recommended_holdout_signals": 30,
        "holdout_signal_concentration": {
            f"{horizon}m": {
                "days_with_signals": result["horizons"][f"{horizon}m_test"]["days_with_signals"],
                "max_signals_on_one_day": result["horizons"][f"{horizon}m_test"]["max_signals_on_one_day"],
            }
            for horizon, _ in TARGETS
        },
        "eligible_horizon_bars_total": eligible,
        "note": ("Zero eligible observations means predictive performance is unmeasurable. "
                 "Fewer than 30 holdout signals per horizon is too small for reliable inference; "
                 "even 30 is not sufficient to validate live profitability. "
                 "Venue coverage, gaps, spread and execution costs remain limitations.")
    }
    result.update({"symbol": args.symbol, "feed": args.feed,
                   "adjustment": "all", "calendar_days_requested": args.days,
                   "bars": len(df), "first_bar": str(df.index.min()),
                   "last_bar": str(df.index.max()), "data_quality": quality,
                   "data_warning": ("IEX is venue-specific; SIP is consolidated, but missing "
                                    "minutes and corporate-action adjustments still require "
                                    "verification before external comparisons.")})
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    (out / "backtest.json").write_text(json.dumps(result, indent=2))
    df[["open", "high", "low", "close", "volume", "vol_ratio",
        "signal", "jump_5m", "jump_15m", "jump_30m",
        "jump_close_5m", "jump_close_15m", "jump_close_30m"]].tail(200).to_csv(
            out / "recent_signals.csv")
    # Timestamped historical signal observations for the interactive research report.
    # Keep all signal candles, not merely the most recent 200 bars.
    signal_cols = ["close", "vol_ratio", "jump_5m", "jump_15m", "jump_30m"]
    signal_events = df.loc[df["signal"], signal_cols].reset_index()
    signal_events["timestamp"] = signal_events["timestamp"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    signal_events = signal_events.where(pd.notnull(signal_events), None)
    (out / "signal_events.json").write_text(
        signal_events.to_json(orient="records", date_format="iso", indent=2))
    # Generate an offline HTML artifact without network access or brokerage actions.
    import subprocess
    import sys
    subprocess.run([sys.executable, str(Path(__file__).with_name("interactive_report.py")),
                    "--results", str(out)], check=True)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
