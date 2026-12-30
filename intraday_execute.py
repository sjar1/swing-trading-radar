"""Intraday momentum confirmation using Alpaca IEX daily bars only.

No order submissions here. Projected current-session IEX volume is compared with
full prior IEX sessions. Indicators incorporate
today's partial daily bar. Missing/stale data fail closed.
"""
import json, os, math, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import pandas as pd
from swing_universe_limits import valid_price
from trading_radar import indicators, swing_research_metrics, UNIVERSE

OUT=Path("docs/data/intraday_signals.json")
EASTERN=ZoneInfo("America/New_York")
BASE="https://data.alpaca.markets"
def api(path,params):
    query=urlencode(params)
    headers={"APCA-API-KEY-ID":os.environ["ALPACA_API_KEY"],
             "APCA-API-SECRET-KEY":os.environ["ALPACA_API_SECRET"]}
    with urlopen(Request(BASE+path+"?"+query,headers=headers),timeout=25) as resp:
        return json.load(resp)
def num(x):
    try:
        value=float(x)
        return value if math.isfinite(value) else None
    except (TypeError,ValueError):return None
def market_hours(now):
    local=now.astimezone(EASTERN)
    minute=local.hour*60+local.minute
    return local.weekday()<5 and 9*60+45<=minute<15*60+45
def participation_checks(rvol, avg15, avg10):
    return {"projected_rvol": rvol >= 0.95, "liquidity": avg15 >= 2_000_000,
            "liquidity_10d": avg10 >= 3_000_000}


def entry_standard(checks, price, ema50, slope, gap, atr_pct):
    """Score all entry checks and allow one measured secondary miss."""
    context = {
        "ema50": price > ema50 if ema50 is not None else None,
        "slope": slope > 0 if slope is not None else None,
        "gap": -2 <= gap <= 2 if gap is not None else None,
        "atr": 2.5 <= atr_pct <= 6.5 if atr_pct is not None else None,
    }
    weights = {
        "price": 5, "liquidity": 5, "liquidity_10d": 5, "projected_rvol": 15, "ema20_trend": 15,
        "rsi": 10, "macd_positive_or_improving": 10, "ema50": 10,
        "slope": 5, "gap": 10, "atr": 10,
    }
    results = {**checks, **context}
    secondary = {"slope", "gap"}
    items = {key: {"weight": weight, "passed": results[key], "required": key not in secondary}
             for key, weight in weights.items()}
    required_passed = all(item["passed"] is True for item in items.values() if item["required"])
    optional = [items[key]["passed"] for key in secondary]
    return {
        "version": 2, "checks": items,
        "score": sum(item["weight"] for item in items.values() if item["passed"] is True),
        "passed": required_passed and None not in optional and optional.count(False) <= 1,
    }


def evaluate_bars(ticker,bars,now):
    local_date=now.astimezone(EASTERN).date()
    records=[]
    for bar in bars:
        timestamp=datetime.fromisoformat(bar["t"].replace("Z","+00:00"))
        day=timestamp.date()
        if day>local_date:continue
        records.append((day,bar))
    records.sort(key=lambda item:item[0])
    prior=[(d,b) for d,b in records if d<local_date]
    current=[b for d,b in records if d==local_date]
    if len(prior)<65 or len(current)!=1:return None
    today=current[0]
    if not all(num(today.get(k)) is not None for k in ("o","h","l","c","v")):return None
    price=num(today["c"]);volume=num(today["v"])
    if price is None or not valid_price(price) or volume<=0:return None
    avg_volume=sum(float(b["v"]) for _,b in prior[-20:])/20
    avg_dollar_volume=sum(float(b["c"])*float(b["v"]) for _,b in prior[-15:])/15
    recent_dollar_volume=sum(float(b["c"])*float(b["v"]) for _,b in prior[-10:])/10
    if avg_volume<=0:return None
    # Approximate full-session IEX volume; avoids comparing a partial day to full days.
    local=now.astimezone(EASTERN)
    elapsed=max(1,min(390,local.hour*60+local.minute-570))
    projected_volume = volume * 390 / elapsed
    rvol = projected_volume / avg_volume
    volume_history = [num(bar.get("v")) for _, bar in prior]
    volume_averages = {}
    for sessions in (30, 60, 90):
        window = volume_history[-sessions:]
        if len(window) == sessions and all(value is not None and value >= 0 for value in window):
            volume_averages[str(sessions)] = round(sum(window) / sessions)
    prior_high=max(float(b["h"]) for _,b in prior[-20:])
    rows=prior[-100:]+[(local_date,today)]
    df=pd.DataFrame([{"Open":float(b["o"]),"High":float(b["h"]),
      "Low":float(b["l"]),"Close":float(b["c"]),"Volume":float(b["v"])}
      for _,b in rows],index=pd.DatetimeIndex([str(d) for d,_ in rows]))
    readings=indicators(df)
    x=readings.iloc[-1]
    trend=price>float(x.ema20)
    prior_macdh=float(indicators(df.iloc[:-1]).iloc[-1].macdh)
    last_closed=readings.iloc[-2]
    previous_ema=num(readings.iloc[-7].ema20)
    closed_ema=num(last_closed.ema20)
    ema_change=(100*(closed_ema/previous_ema-1)
                if closed_ema is not None and previous_ema and previous_ema>0 else None)
    atr=num(last_closed.atr)
    close=num(last_closed.Close)
    atr_pct=100*atr/close if atr is not None and close and close>0 else None
    checks={"price":valid_price(price),
            **participation_checks(rvol, avg_dollar_volume, recent_dollar_volume),
            "ema20_trend":trend,
            "rsi":40<=float(x.rsi)<=75,
            "macd_positive_or_improving":float(x.macdh)>0 or float(x.macdh)>prior_macdh}
    gap = 100 * (prior_high - price) / prior_high if prior_high > 0 else None
    standard = entry_standard(checks, price, num(last_closed.ema50), ema_change, gap, atr_pct)
    stop=round(price-2*float(x.atr),2)
    qualified=bool(standard["passed"] and 0<stop<price)
    return {"ticker":ticker,"date":str(local_date),"price":round(price,2),
       "projected_rvol_raw":rvol,"rvol":round(rvol,2),"rsi":round(float(x.rsi),1),
       "score":standard["score"],"entry_standard":standard,"strategy":"momentum" if qualified else "watch",
       "qualified":qualified,"stop_reference":stop if qualified else None,
       "avg_iex_daily_dollar_volume_10d":recent_dollar_volume,
       "filter_checks":checks,"rejection_reasons":[k for k,v in checks.items() if not v],
       "signal_readings":{"ema20":float(x.ema20),"macd_histogram":float(x.macdh),
                          "prior_macd_histogram":prior_macdh,"stop_reference":stop,
                          "ema50":num(last_closed.ema50),"ema20_change_5_sessions_pct":ema_change,
                          "atr_pct_previous_close":atr_pct,
                          "gap_to_prior_high_pct":gap},
       "swing_research":swing_research_metrics(readings.iloc[:-1], entry_price=price),
       "prior_20d_high":round(prior_high,2),
       "data_source":"Alpaca IEX daily bars; partial current session",
       "volume_method":"Projected full-session IEX volume / average 20 completed IEX sessions (approximate)",
       "avg_iex_daily_dollar_volume":round(avg_dollar_volume,2),
       "volume_comparison": {
           "current": round(volume), "previous": volume_history[-1],
           "projected": round(projected_volume), "projected_remaining": round(projected_volume - volume),
           "averages": volume_averages,
       }}
def completed_bars_by_symbol(tickers, start, end):
    """Fetch multi-symbol IEX bars, discarding incomplete batches on API errors."""
    history, errors = {}, []
    for offset in range(0, len(tickers), 60):
        batch = tickers[offset:offset + 60]
        params = {"symbols": ",".join(batch), "timeframe": "1Day", "start": start,
                  "end": end, "limit": 10000, "feed": "iex", "adjustment": "raw"}
        staged = {symbol: [] for symbol in batch}
        tokens = set()
        try:
            while True:
                page = api("/v2/stocks/bars", params)
                for symbol, bars in (page.get("bars") or {}).items():
                    if symbol in staged:
                        staged[symbol].extend(bars)
                token = page.get("next_page_token")
                if not token:
                    break
                if token in tokens or len(tokens) >= len(batch):
                    raise ValueError("Incomplete bars pagination")
                tokens.add(token)
                params["page_token"] = token
        except Exception as exc:
            errors.append("Historical bars batch " + ",".join(batch) + ": " + type(exc).__name__)
            continue
        history.update(staged)
    return history, errors


def pressure(window):
    """Bot 2 volume-weighted close location on completed daily bars."""
    total = weight = 0.0
    for bar in window:
        h, l, c, v = (num(bar.get(k)) for k in ("h", "l", "c", "v"))
        if None in (h, l, c, v) or not 0 < l <= c <= h or v <= 0:
            return None
        weight += v
        total += v * ((2*c-h-l)/(h-l) if h > l else 0)
    return total / weight if weight else None


def swing_context(item, bars, spy, quote, now):
    """Read-only. Never modify scores, order plans, or confirmation history."""
    out = {}
    points = item.get("entry_observations", [])
    if len(points) == 3 and all(num(p.get("rvol")) is not None for p in points):
        out["min_rvol"] = round(min(float(p["rvol"]) for p in points), 4)
        out["sustained_volume"] = out["min_rvol"] >= 1.25
    if isinstance(quote, dict) and quote.get("t"):
        bid, ask = num(quote.get("bp")), num(quote.get("ap"))
        age = (now - datetime.fromisoformat(quote["t"].replace("Z", "+00:00"))).total_seconds()
        if 0 <= age <= 60 and bid and ask and 0 < bid < ask:
            spread = round(ask-bid, 6)
            out.update(spread=spread, ask=ask, quote_age=round(age, 1),
                       cost_per_share=max(.02, round(spread+.01, 6)))
    today = now.astimezone(EASTERN).date()
    def completed(series):
        result = {}
        for bar in series:
            d = datetime.fromisoformat(bar["t"].replace("Z", "+00:00")).date()
            if d < today:
                result[d] = bar
        return result
    market = completed(spy)
    days = sorted(market)[-10:]
    if len(days) != 10 or (today-days[-1]).days > 4:
        return out
    stock = completed(bars)
    if any(d not in stock for d in days):
        return out
    window = [stock[d] for d in days]
    old, recent = pressure(window[:5]), pressure(window[5:])
    if old is not None and recent is not None:
        out.update(pressure_5d=round(recent, 4), prior_pressure=round(old, 4),
                   accelerating=recent > 0 and recent > old + 1e-10)
    closes = [num(series[d].get("c")) for series in (stock,market) for d in (days[-6],days[-1])]
    if all(x and x > 0 for x in closes):
        a,b,c,d = closes
        out["vs_spy_pp"] = round(100*(b/a-d/c), 3)
    return out


def benchmark_regime(bars, session):
    """Price-only market regime using completed SPY closes."""
    completed = {}
    for bar in bars:
        day = datetime.fromisoformat(bar["t"].replace("Z", "+00:00")).date()
        close = num(bar.get("c"))
        if day < session and close is not None and close > 0:
            completed[day] = close
    dates = sorted(completed)
    if len(dates) < 200 or (session - dates[-1]).days > 4:
        return None
    closes = [completed[day] for day in dates[-200:]]
    last, sma = closes[-1], sum(closes) / 200
    return {"ticker": "SPY", "as_of": dates[-1].isoformat(), "close": last,
            "sma200": sma, "above_sma200": last > sma}


def entry_confirmation(signal, previous, scan_at, trade_time):
    """Keep the last three consecutive qualifying observations, never reuse a trade."""
    signal["entry_observations"] = []
    if not signal.get("qualified") or signal.get("entry_standard", {}).get("passed") is not True:
        return "not_qualified"
    point = {"scan": scan_at.isoformat(), "trade": trade_time.isoformat(),
             "ema20": signal["signal_readings"]["ema20"], "price": signal["price"],
             "rvol": signal.get("projected_rvol_raw")}
    signal["entry_observations"] = [point]
    previous = previous or {}
    if (previous.get("qualified") is not True or previous.get("date") != signal.get("date")
            or previous.get("entry_standard", {}).get("version") != 2
            or previous["entry_standard"].get("passed") is not True):
        return "awaiting_second_scan"
    try:
        prior = previous["entry_observations"][-2:]
        last = prior[-1]
        elapsed = (scan_at - datetime.fromisoformat(last["scan"])).total_seconds()
        if not 90 <= elapsed <= 180:
            return "awaiting_second_scan"
        if trade_time <= datetime.fromisoformat(last["trade"]):
            signal["entry_observations"] = []
            return "awaiting_fresh_trade"
        if any(point["price"] <= p["ema20"] for p in prior):
            return "lost_first_scan_trigger"
    except (IndexError, KeyError, TypeError, ValueError):
        return "awaiting_second_scan"
    signal["entry_observations"] = prior + [point]
    if len(prior) < 2:
        return "awaiting_third_scan"
    signal["first_signal_trade_at"] = prior[0]["trade"]
    return "confirmed"


def main():
    now=datetime.now(timezone.utc)
    if not market_hours(now):
        print("Outside regular-session execution window; no intraday orders")
        return
    try:
        prior = json.loads(OUT.read_text())
        if prior.get("mode") != "intraday_iex":
            prior = {}
        prior_stamp = datetime.fromisoformat(prior["generated_at"].replace("Z", "+00:00"))
        previous = {row["ticker"]: row for row in prior["signals"]}
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        prior_stamp, previous = now, {}
    if prior_stamp.tzinfo is None:
        prior_stamp, previous = now, {}
    tickers=list(dict.fromkeys(t.strip().upper() for t in UNIVERSE if t.strip()))
    start=(now-timedelta(days=205)).date().isoformat()
    results=[]
    started=time.monotonic()
    history,errors=completed_bars_by_symbol(tickers,start,now.isoformat())
    benchmark_start = (now - timedelta(days=370)).date().isoformat()
    benchmark, benchmark_errors = completed_bars_by_symbol(
        ["SPY"], benchmark_start, now.isoformat())
    errors.extend(benchmark_errors)
    market_regime = benchmark_regime(benchmark.get("SPY", []), now.astimezone(EASTERN).date())
    import swing_events as events
    scan_symbols = list(dict.fromkeys(tickers + list(events.BENCHMARKS) + list(events.SECTORS.values())))
    snapshots={}
    for offset in range(0,len(scan_symbols),100):
        try:
            page=api("/v2/stocks/snapshots",{"symbols":",".join(scan_symbols[offset:offset+100]),"feed":"iex"})
            snapshots.update(page.get("snapshots",page))
        except (OSError,ValueError,RuntimeError) as exc:
            errors.append(f"Snapshots {offset}: {type(exc).__name__}")
    now=datetime.now(timezone.utc)
    for ticker in tickers:
        try:
            bars=history.get(ticker)
            if not bars:continue
            snapshot=snapshots.get(ticker) or {}
            daily=snapshot.get("dailyBar") or {}
            trade=snapshot.get("latestTrade") or {}
            # The snapshot supplies the current partial session, while historical
            # daily bars supply only completed sessions.
            current_date=now.astimezone(EASTERN).date()
            latest_price=num(trade.get("p"))
            if not daily or latest_price is None or latest_price<=0:continue
            ts=trade.get("t")
            if not ts:continue
            trade_time=datetime.fromisoformat(ts.replace("Z","+00:00"))
            if (now-trade_time).total_seconds()>300 or (now-trade_time).total_seconds()<0:continue
            if trade_time.astimezone(EASTERN).date()!=current_date:continue
            current_bar={"t":now.isoformat(),"o":daily.get("o"),"h":daily.get("h"),
               "l":daily.get("l"),"c":latest_price,"v":daily.get("v")}
            bars=[b for b in bars if datetime.fromisoformat(b["t"].replace("Z","+00:00")).date()<current_date]
            bars.append(current_bar)
            item=evaluate_bars(ticker,bars,now)
            if item:
                item["signal_trade_at"] = trade_time.isoformat()
                item["entry_confirmation"] = entry_confirmation(
                    item, previous.get(ticker), now, trade_time)
                results.append(item)
        except Exception as exc:
            errors.append(ticker+": "+type(exc).__name__)
    print("Intraday data scan: requested",len(tickers),"symbols, valid",len(results),
          "errors",len(errors),"elapsed_seconds",round(time.monotonic()-started,1))
    if errors:print("Data issues (first 10):","; ".join(errors[:10]))
    if not results:
        raise RuntimeError("No valid intraday IEX bars; no orders")
    for item in results:
        symbol = item["ticker"]
        try:
            item["swing_context"] = swing_context(item, history[symbol], benchmark.get("SPY", []),
                                                  (snapshots.get(symbol) or {}).get("latestQuote"), now)
        except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError):
            item["swing_context"] = {}
    try:
        watch = json.loads((OUT.parent/"intraday.json").read_text())
        if not 0 <= (now-datetime.fromisoformat(watch["generated_at"])).total_seconds() <= 1200:
            watch = {}
    except (OSError, ValueError, TypeError, KeyError):
        watch = {}
    guard = events.market_snapshot(snapshots, tickers, prior if previous else {}, now,
                                   watch.get("warning_profiles", {}))
    # Reuse the free news endpoint for confirmed names outside the warning list.
    missing = [dict(ticker=r["ticker"], readiness_score=100) for r in results
               if r.get("entry_confirmation") == "confirmed"
               and r["ticker"] not in watch.get("news", {}).get("items", {})]
    extra = {}
    if missing:
        from intraday_watch import recent_warning_news
        extra = recent_warning_news(missing, now)
    for row in results:
        if row.get("entry_confirmation") == "confirmed":
            row["company_check"] = events.company_check(row["ticker"],
                dict(watch, news=extra) if row["ticker"] in extra.get("items", {}) else watch, now)
    payload={"generated_at":now.isoformat(),"mode":"intraday_iex",
      "market_guard":guard,
      "symbols_requested":len(tickers), "symbols_evaluated":len(results),
      "swing_research_market_regime":market_regime,
      "signals":sorted(results,key=lambda s:s["score"],reverse=True),
      "errors":errors,"execution_note":"Two-minute scan target. PAPER entry requires three qualifying scans; projected IEX volume is approximate."}
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(payload,indent=2)+"\n")
    print("Intraday confirmations:",sum(s["qualified"] for s in results),"of",len(results))
if __name__=="__main__":main()
