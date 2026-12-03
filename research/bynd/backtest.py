#!/usr/bin/env python3
"""BYND research-only intraday breakout backtest. Never submits orders."""
import argparse
import datetime as dt
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

def fetch_bars(symbol, days, feed):
    key = os.getenv("APCA_API_KEY_ID") or os.getenv("ALPACA_API_KEY")
    secret = os.getenv("APCA_API_SECRET_KEY") or os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise RuntimeError("Alpaca market-data credentials missing (APCA_API_KEY_ID/APCA_API_SECRET_KEY)")
    end = dt.datetime.now(dt.timezone.utc)
    start = end - dt.timedelta(days=days)
    url = "https://data.alpaca.markets/v2/stocks/bars"
    bars, token = [], None
    while True:
        params = {"symbols": symbol, "timeframe": "1Min", "start": start.isoformat(), "end": end.isoformat(),
                  "limit": 10000, "adjustment": "all", "feed": feed, "sort": "asc"}
        if token:
            params["page_token"] = token
        req = urllib.request.Request(url + "?" + urllib.parse.urlencode(params),
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
        with urllib.request.urlopen(req, timeout=40) as response:
            payload = json.load(response)
        bars.extend(payload.get("bars", {}).get(symbol, []))
        token = payload.get("next_page_token")
        if not token:
            break
    if not bars:
        raise RuntimeError("No bars returned; check subscription, feed and requested dates")
    frame = pd.DataFrame(bars).rename(columns={"t":"timestamp","o":"open","h":"high","l":"low","c":"close","v":"volume"})
    frame["timestamp"] = pd.to_datetime(frame["timestamp"], utc=True)
    frame = frame.sort_values("timestamp").drop_duplicates("timestamp").set_index("timestamp")
    # Regular US equity session only; exclude extended-hours gaps and reset by trading day.
    local = frame.index.tz_convert("America/New_York")
    frame = frame[(local.hour * 60 + local.minute >= 570) & (local.hour * 60 + local.minute < 960)].copy()
    return frame

def build_features(df):
    x = df.copy()
    day = pd.Series(x.index.tz_convert("America/New_York").date, index=x.index)
    x["day"] = day
    x["minute"] = x.groupby("day").cumcount()
    x["ret5"] = x.groupby("day")["close"].pct_change(5)
    x["sma20"] = x.groupby("day")["close"].transform(lambda v: v.rolling(20).mean())
    x["sma50"] = x.groupby("day")["close"].transform(lambda v: v.rolling(50).mean())
    x["vol_ratio"] = x["volume"] / x.groupby("day")["volume"].transform(lambda v: v.shift(1).rolling(20).mean()).replace(0, np.nan)
    x["breakout20"] = x["close"] > x.groupby("day")["high"].transform(lambda v: v.shift(1).rolling(20).max())
    x["ema12"] = x.groupby("day")["close"].transform(lambda v: v.ewm(span=12, adjust=False).mean())
    x["ema26"] = x.groupby("day")["close"].transform(lambda v: v.ewm(span=26, adjust=False).mean())
    macd = x["ema12"] - x["ema26"]
    x["macd_hist"] = macd - macd.groupby(x["day"]).transform(lambda v: v.ewm(span=9, adjust=False).mean())
    x["bb_width"] = (4 * x.groupby("day")["close"].transform(lambda v: v.rolling(20).std())) / x["sma20"]
    x["bb_tight"] = x["bb_width"] < x.groupby("day")["bb_width"].transform(lambda v: v.shift(1).rolling(50).quantile(.25))
    x["signal"] = (x["breakout20"] & (x["vol_ratio"] >= 2) &
                   (x["close"] > x["sma20"]) & (x["sma20"] > x["sma50"]) &
                   (x["macd_hist"] > 0))
    # Avoid overnight and irregular timestamp gaps when assigning forward labels.
    for horizon, threshold in [(5,.01),(15,.02),(30,.03)]:
        future_high = pd.concat([x["high"].shift(-k) for k in range(1,horizon+1)],axis=1).max(axis=1)
        gaps = x.index.to_series().diff().ne(pd.Timedelta(minutes=1)).astype(int).cumsum()\n        valid = (gaps == gaps.shift(-horizon)) & (x["day"] == x["day"].shift(-horizon)) & (
            (x.index.to_series().shift(-horizon) - x.index.to_series()) ==
            pd.Timedelta(minutes=horizon))
        x[f"jump_{horizon}m"] = np.where(valid, (future_high / x["close"] - 1 >= threshold).astype(float), np.nan)
    return x

def evaluate(df):
    days = sorted(df["day"].unique())
    if len(days) < 12:
        raise RuntimeError("Need at least 12 trading sessions for chronological evaluation")
    cut = days[int(len(days)*.7)]
    results = {"sessions":len(days),"train_sessions":sum(d < cut for d in days),
               "test_sessions":sum(d >= cut for d in days),"cutoff_day":str(cut),
               "note":"Exploratory fixed-rule backtest; overlapping signals are dependent, and high-price labels ignore execution/slippage.",
               "horizons":{}}
    for h in (5,15,30):
        label = f"jump_{h}m"
        for name, part in (("train",df[df["day"] < cut]),("test",df[df["day"] >= cut])):
            valid = part.dropna(subset=[label,"vol_ratio","sma50"])
            signals = valid[valid["signal"]]
            hits = int(signals[label].sum())
            results["horizons"][f"{h}m_{name}"] = {
                "signals":len(signals),"hits":hits,
                "hit_rate":round(hits/len(signals),4) if len(signals) else None,
                "baseline_rate":round(float(valid[label].mean()),4) if len(valid) else None}
    return results

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol",default="BYND")
    parser.add_argument("--days",type=int,default=60)
    parser.add_argument("--feed",choices=["iex","sip"],default="iex")
    parser.add_argument("--output",default="research/bynd/results")
    args = parser.parse_args()
    df = build_features(fetch_bars(args.symbol.upper(),args.days,args.feed))
    result = evaluate(df)
    result.update({"symbol":args.symbol.upper(),"feed":args.feed,
                   "bars":len(df),"first_bar":str(df.index.min()),"last_bar":str(df.index.max()),
                   "data_warning":"IEX may represent only a subset of US equity volume; do not compare it directly with consolidated exchange volume."})
    output = Path(args.output)
    output.mkdir(parents=True,exist_ok=True)
    (output/"backtest.json").write_text(json.dumps(result,indent=2))
    df[["open","high","low","close","volume","vol_ratio","signal"]].tail(200).to_csv(output/"recent_signals.csv")
    print(json.dumps(result,indent=2))

if __name__ == "__main__":
    main()
