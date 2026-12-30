"""Read-only intraday watchlist using Alpaca IEX snapshots and daily indicator context.

This script NEVER submits orders. IEX data may omit non-IEX trades.
"""
import json, os, math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd
from swing_universe_limits import (
    LIQUIDITY_SESSIONS, MIN_AVERAGE_DOLLAR_VOLUME, valid_price, meets_universe_limits,
)
import yfinance as yf
from trading_radar import indicators, UNIVERSE

OUT=Path("docs/data/intraday.json")
def recent_warning_news(results, now):
    """Optional read-only Alpaca news, limited to warning candidates."""
    from datetime import timedelta
    symbols = [r["ticker"] for r in sorted(results, key=lambda r: -r["readiness_score"])
               if r["readiness_score"] > 65][:50]
    if not symbols:
        return {"status": "no_candidates", "items": {}}
    items = {symbol: [] for symbol in symbols}
    try:
        query = urlencode({"symbols": ",".join(symbols), "start": (now-timedelta(hours=72)).isoformat(),
                           "end": now.isoformat(), "limit": 50, "sort": "desc"})
        headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
                   "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
        with urlopen(Request("https://data.alpaca.markets/v1beta1/news?"+query, headers=headers), timeout=10) as resp:
            payload = json.load(resp)
        for article in payload.get("news", []):
            if not article.get("headline") or not article.get("url", "").startswith("https://"):
                continue
            for symbol in article.get("symbols", []):
                if symbol in items and len(items[symbol]) < 5:
                    items[symbol].append({k: article.get(k) for k in ("headline", "url", "source", "created_at")})
        return {"status": "partial" if payload.get("next_page_token") else "ok", "items": items}
    except Exception as exc:
        print("Optional news unavailable:", type(exc).__name__)
        return {"status": "unavailable", "items": {}}


def fetch_snapshots(tickers):
    out = {}
    for start in range(0,len(tickers),100):
        try:
            out.update(snapshot_batch(tickers[start:start+100]))
        except (OSError, ValueError) as exc:
            print("IEX snapshot batch unavailable", start, type(exc).__name__)
    return out


def snapshot_batch(tickers):
    query=urlencode({"symbols":",".join(tickers),"feed":"iex"})
    url="https://data.alpaca.markets/v2/stocks/snapshots?"+query
    headers={"APCA-API-KEY-ID":os.environ["ALPACA_API_KEY"],
             "APCA-API-SECRET-KEY":os.environ["ALPACA_API_SECRET"]}
    with urlopen(Request(url,headers=headers),timeout=25) as resp:
        payload=json.load(resp)
        # Alpaca multi-symbol snapshots are keyed directly by ticker.
        return payload.get("snapshots",payload)
def finite(value):
    try:
        v=float(value)
        return v if math.isfinite(v) else None
    except (ValueError,TypeError):
        return None
EASTERN = ZoneInfo("America/New_York")
PACE_THRESHOLD = 1.5
READINESS_VERSION = 2
READINESS_WEIGHTS = {
    "trend": 18, "near_high": 10, "macd": 12, "rsi": 10, "breakout": 10,
    "volume_pace": 15, "prior_volume": 10, "atr_range": 8, "ema_slope": 7,
}
PRIOR_RVOL_MIN = 1.2
ATR_PCT_MIN, ATR_PCT_MAX = 2.5, 6.5


def score_readiness(checks):
    return sum(weight for name, weight in READINESS_WEIGHTS.items() if checks.get(name) is True)


def watch_volume(row, now, prior, sessions):
    """Compare IEX cumulative volume at the same time on five observed sessions."""
    session = now.date().isoformat()
    minute = now.hour * 60 + now.minute
    volume = row["iex_day_volume"]
    stamp = row.get("trade_timestamp")
    if not 570 <= minute < 960 or not stamp or volume is None:
        return
    quote_time = datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone(EASTERN)
    if quote_time.date() != now.date() or not 0 <= (now - quote_time).total_seconds() <= 180:
        return

    historical = sorted(day for day in sessions if day < session)[-5:]
    samples = []
    for day in historical:
        buckets = sessions[day].get(row["ticker"], {})
        matches = [int(key) for key in buckets if 0 <= minute - int(key) <= 2]
        if matches:
            samples.append(buckets[str(max(matches))])
    sessions.setdefault(session, {}).setdefault(row["ticker"], {})[str(minute)] = volume
    elapsed = None
    if prior and prior.get("pace_checked_at"):
        before = datetime.fromisoformat(prior["pace_checked_at"]).astimezone(EASTERN)
        if before.date() == now.date():
            elapsed = (now - before).total_seconds()
    fresh_prior = elapsed is not None and 45 <= elapsed <= 300
    previous_volume = prior.get("iex_day_volume") if fresh_prior else None
    delta = volume - previous_volume if previous_volume is not None and volume >= previous_volume else None
    baseline = sum(samples) / 5 if len(samples) == 5 else None
    pace = volume / baseline if baseline else None
    strong = pace is not None and pace >= PACE_THRESHOLD and -2 <= row["gap_to_breakout_pct"] <= 2
    confirmed = bool(strong and fresh_prior and prior.get("pace_strong") and delta and
                     row["price"] > prior["price"] and stamp != prior.get("trade_timestamp"))
    row.setdefault("readiness_checks", {})["volume_pace"] = pace >= PACE_THRESHOLD if pace is not None else None
    row.update(pace_checked_at=now.isoformat(), pace_sessions=len(samples),
               pace_ratio=round(pace, 2) if pace is not None else None,
               pace_strong=strong, volume_since_prior_scan=delta, volume_watch=confirmed)


def profile_text(value):
    if not isinstance(value, str) or value.strip().lower() in {
        "", "none", "null", "n/a", "unknown", "unavailable", "-", "—"
    }:
        return ""
    return value.strip()


def lookup_profiles(batch, send):
    from concurrent.futures import ThreadPoolExecutor, as_completed
    from refresh_universe import historical_extremes

    def lookup(ticker, kind):
        key = ticker.replace(".", "-")
        stock = yf.Ticker(key)
        if kind == "identity":
            info = stock.get_info()
            if info.get("symbol", "").upper() != key:
                return {}
            name = profile_text(info.get("longName")) or profile_text(info.get("shortName"))
            industry = profile_text(info.get("industry"))
            fund = info.get("quoteType") == "ETF"
            if fund:
                industry = "ETF · " + (profile_text(info.get("category")) or "Exchange-traded fund")
            return {"name": name, "industry": industry, "fund": fund, "sector": profile_text(info.get("sector"))}
        if kind == "earnings":
            rows = stock.get_earnings_dates(limit=12)
            quarters = []
            for day, row in rows.sort_index(ascending=False).iterrows():
                try:
                    actual, estimate = float(row["Reported EPS"]), float(row["EPS Estimate"])
                except (TypeError, ValueError, KeyError):
                    continue
                if day.date() <= datetime.now(EASTERN).date() and all(map(math.isfinite, (actual, estimate))):
                    quarters.append(dict(reported_on=day.strftime("%Y-%m-%d"),
                                         actual_eps=actual, estimated_eps=estimate))
                if len(quarters) == 4:
                    break
            today = datetime.now(EASTERN).date()
            future = sorted(d.date().isoformat() for d in rows.index if d.date() >= today)
            result = {"quarterly_eps": quarters} if quarters else {}
            if future:
                result["next_earnings"] = future[0]
            return result
        daily = kind == "daily"
        bars = stock.history(period="1y" if daily else "max", interval="1d" if daily else "1mo",
                             auto_adjust=True, timeout=4)
        if bars.empty:
            return {}
        if daily:
            bars = bars.loc[bars.index >= bars.index.max() - pd.Timedelta(weeks=52)]
        levels = historical_extremes(bars)
        if not all(k in levels for k in ("high", "low")):
            return {}
        if daily:
            return {"range_52_week": levels}
        return {"range_available_history": levels, "history_start": bars.index.min().strftime("%Y-%m")}

    with ThreadPoolExecutor(max_workers=6) as pool:
        tasks = {pool.submit(lookup, ticker, kind): ticker for ticker, kinds in batch.items() for kind in kinds}
        for future in as_completed(tasks):
            try:
                send.send((tasks[future], future.result()))
            except Exception:
                continue


def warning_profiles(results, previous, directory, now):
    import multiprocessing
    import re
    import time

    profiles = dict(previous.get("warning_profiles", {}))
    scores = {row["ticker"]: row["readiness_score"] for row in results}
    queue = []
    tasks = {}
    today = datetime.fromtimestamp(now, EASTERN).date().isoformat()
    for ticker, score in scores.items():
        base = directory.get(ticker, {})
        issuer = profile_text(base.get("name"))
        profile = profiles.setdefault(ticker, {})
        if issuer and profile.get("issuer") != issuer:
            profile.clear()
            profile["issuer"] = issuer
        if issuer and issuer != ticker:
            profile["name"] = issuer
        industry = profile_text(base.get("industry"))
        if industry:
            profile["industry"] = industry
        elif re.search(r"\bETF\b", issuer, re.I) and not profile.get("industry"):
            profile["industry"] = "Exchange-traded fund (ETF)"
        if re.match(r"^(Exchange-traded fund|ETF\b)", profile.get("industry", ""), re.I):
            profile["fund"] = True
        kinds = []
        if (not profile.get("industry") or not profile.get("name")
                or (score > 65 and not profile.get("fund") and not profile.get("sector")
                    and profile.get("sector_attempt") != today)):
            kinds.append("identity")
        if score > 65:
            if profile.get("range_day") != today:
                kinds.append("daily")
            if profile.get("history_day") != today:
                kinds.append("monthly")
            if not profile.get("fund") and profile.get("eps_day") != today:
                kinds.append("earnings")
        last = profile.get("detail_attempt", 0)
        if kinds and now - last >= 600:
            tasks[ticker] = kinds
            queue.append((score <= 65, last, -score, ticker))
    batch = {item[-1]: tasks[item[-1]] for item in sorted(queue)[:8]}
    if not batch:
        return profiles
    for ticker in batch:
        profiles[ticker]["detail_attempt"] = now
        if "identity" in batch[ticker]:
            profiles[ticker]["sector_attempt"] = today
    # Bound optional network work even if a provider stalls. Keep partial results.
    ctx = multiprocessing.get_context("spawn")
    receive, send = ctx.Pipe(duplex=False)
    worker = ctx.Process(target=lookup_profiles, args=(batch, send), daemon=True)
    worker.start()
    send.close()
    deadline = time.monotonic() + 5
    try:
        while receive.poll(max(0, deadline - time.monotonic())):
            ticker, fields = receive.recv()
            profile = profiles[ticker]
            for key, value in fields.items():
                if value and (key != "name" or not profile.get(key)):
                    profile[key] = value
            for key, stamp in (("range_52_week", "range_day"), ("range_available_history", "history_day"),
                               ("quarterly_eps", "eps_day")):
                if fields.get(key):
                    profile[stamp] = today
    except EOFError:
        pass
    finally:
        receive.close()
        if worker.is_alive():
            worker.kill()
        worker.join(timeout=1)
    return profiles


def main():
    tickers=list(dict.fromkeys(t.strip().upper() for t in UNIVERSE if t.strip()))
    try:
        previous = json.loads(OUT.read_text())
    except (OSError, ValueError):
        previous = {}
    prior_rows = {row["ticker"]: row for row in previous.get("items", [])}
    cache = previous.get("volume_pace_sessions", {})
    sessions = {day: cache[day] for day in sorted(cache)[-6:]}
    from refresh_universe import historical_frames
    frames=historical_frames(tickers,datetime.now(timezone.utc))
    snapshots=fetch_snapshots(tickers)
    scan_time = datetime.now(EASTERN)
    print("Alpaca IEX snapshots received:",len(snapshots),"for",len(tickers),"symbols")
    results=[]; errors=[]
    for ticker in tickers:
        try:
            df=frames[ticker]
            df=df.dropna(subset=["Open","High","Low","Close","Volume"])
            if len(df)<65:
                errors.append(ticker+": insufficient historical daily bars")
                continue
            # Use only prior completed sessions for breakout, RSI, EMA and MACD context.
            df=df.sort_index()
            today=datetime.now(timezone.utc).date()
            if df.index[-1].date()>=today:df=df.iloc[:-1]
            if len(df)<65:
                errors.append(ticker+": insufficient completed daily bars")
                continue
            d=indicators(df)
            x=d.iloc[-1]
            snap=snapshots.get(ticker) or {}
            trade=snap.get("latestTrade") or {}
            minute=snap.get("minuteBar") or {}
            daily=snap.get("dailyBar") or {}
            price=finite(trade.get("p")) or finite(minute.get("c")) or finite(daily.get("c"))
            if price is None or price<=0:
                errors.append(ticker+": missing IEX last trade, minute bar and daily bar price")
                continue
            high20=float(d.High.tail(20).max())
            ema20=float(x.ema20);ema50=float(x.ema50)
            rsi=float(x.rsi);macdh=float(x.macdh)
            gap=(high20-price)/high20*100 if high20>0 else None
            dollar_vol=float((d.Close*d.Volume).tail(LIQUIDITY_SESSIONS).mean())
            trend=price>ema20 and price>ema50
            breakout=price>high20
            near=gap is not None and -2<=gap<=2
            # IEX daily volume is not comparable with consolidated daily history;
            # display it separately, never use it as a qualification trigger.
            volume=finite(daily.get("v"))
            prior_rvol=finite(x.rvol)
            warning=bool(meets_universe_limits(price, dollar_vol) and trend and near and
                         50<=rsi<=78 and macdh>0)
            atr = finite(x.atr)
            close = finite(x.Close)
            atr_pct = 100 * atr / close if atr is not None and close and close > 0 else None
            earlier_ema = finite(d.iloc[-6].ema20)
            ema_slope = 100 * (ema20 / earlier_ema - 1) if earlier_ema and earlier_ema > 0 else None
            results.append({"ticker":ticker,"price":round(price,2),
              "trade_timestamp":trade.get("t") or minute.get("t"),
              "previous_20d_high":round(high20,2),"gap_to_breakout_pct":round(gap,2),
              "ema20":round(ema20,2),"ema50":round(ema50,2),
              "rsi_previous_close":round(rsi,1),"macd_hist_previous_close":round(macdh,4),
              "iex_day_volume":int(volume) if volume is not None else None,
              "previous_close_rvol":round(prior_rvol,2) if prior_rvol is not None else None,
              "early_warning":warning,"breakout_above_prior_high":breakout,
              "readiness_version":READINESS_VERSION,
              "readiness_weights":READINESS_WEIGHTS,
              "atr_pct_previous_close":round(atr_pct, 2) if atr_pct is not None else None,
              "ema20_change_5_sessions_pct":round(ema_slope, 2) if ema_slope is not None else None,
              "readiness_checks":{
                "trend":trend,"near_high":near,"macd":macdh>0,"rsi":50<=rsi<=78,
                "breakout":breakout,
                "volume_pace":None,
                "prior_volume":prior_rvol>=PRIOR_RVOL_MIN if prior_rvol is not None else None,
                "atr_range":ATR_PCT_MIN<=atr_pct<=ATR_PCT_MAX if atr_pct is not None else None,
                "ema_slope":ema_slope>0 if ema_slope is not None else None,
                "price":valid_price(price),
                "liquidity":dollar_vol>=MIN_AVERAGE_DOLLAR_VOLUME,
              },
              "average_daily_dollar_volume":dollar_vol if math.isfinite(dollar_vol) else None,
              "readiness_limits":{"min_price":None,"max_price":None,
                "min_dollar_volume":MIN_AVERAGE_DOLLAR_VOLUME,"liquidity_sessions":LIQUIDITY_SESSIONS,
              "volume_pace_min":PACE_THRESHOLD,"prior_rvol_min":PRIOR_RVOL_MIN,
              "atr_pct_min":ATR_PCT_MIN,"atr_pct_max":ATR_PCT_MAX},
              "context_date":str(d.index[-1].date())})
        except Exception as exc:
            errors.append(ticker+": "+type(exc).__name__+": "+str(exc)[:160])
    if not results:
        raise RuntimeError("No intraday prices available; diagnostics: "+"; ".join(errors[:8]))
    for row in results:
        prior = prior_rows.get(row["ticker"])
        watch_volume(row, scan_time, prior, sessions)
        row["readiness_score"] = score_readiness(row["readiness_checks"])
        prior_score = (prior.get("readiness_score")
                       if prior and prior.get("readiness_version") == READINESS_VERSION else None)
        row["readiness_delta"] = (
            row["readiness_score"] - prior_score if type(prior_score) is int else None
        )
    sessions = {day: sessions[day] for day in sorted(sessions)[-6:]}
    results.sort(key=lambda x:(not x.get("volume_watch"),not x["early_warning"],-x["readiness_score"],abs(x["gap_to_breakout_pct"])))
    OUT.parent.mkdir(parents=True,exist_ok=True)
    profiles = previous.get("warning_profiles", {})
    try:
        directory = json.loads(OUT.with_name("universe.json").read_text())["company_metadata"]
        profiles = warning_profiles(results, previous, directory, int(scan_time.timestamp()))
    except Exception as exc:
        print("Skipping optional company enrichment:", type(exc).__name__)
    news = recent_warning_news(results, datetime.now(timezone.utc))
    OUT.write_text(json.dumps({"news":news,"warning_profiles":profiles,"generated_at":datetime.now(timezone.utc).isoformat(),
      "source":"Alpaca IEX snapshot prices; completed-session daily indicators",
      "disclaimer":"IEX-only prices and volumes may differ from consolidated market data. RSI/MACD/EMA use prior daily close. Read-only early warnings, NOT buy signals or orders.",
      "items":results,"errors":errors,"volume_pace_sessions":sessions},indent=2)+"\n")
    print("Saved intraday snapshot:",len(results),"tickers;",sum(x["early_warning"] for x in results),"early warnings")
if __name__=="__main__":main()
