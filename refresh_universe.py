"""Daily, rules-based universe rotation for PAPER-only Trading Radar.

Ranks all eligible stocks by volatility, momentum and liquidity from a transparent
Alpaca US equity directory. Does not place orders. Falls back to previous verified
universe on data outages; never invents missing market data.
"""
import json, math, os, sys
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from swing_universe_limits import LIQUIDITY_SESSIONS, valid_symbol, MIN_AVERAGE_DOLLAR_VOLUME, meets_universe_limits
import yfinance as yf

OUT=Path("docs/data/universe.json")
def choose(data):
    ranked=[]
    for ticker,df in data.items():
        if df is None or len(df)<65:continue
        df=df.sort_index()
        close=pd.to_numeric(df["Close"],errors="coerce")
        high=pd.to_numeric(df["High"],errors="coerce")
        low=pd.to_numeric(df["Low"],errors="coerce")
        volume=pd.to_numeric(df["Volume"],errors="coerce")
        if any(x.tail(21).isna().any() for x in (close,high,low,volume)):continue
        price=float(close.iloc[-1])
        liquidity=float((close*volume).tail(LIQUIDITY_SESSIONS).mean())
        if not (meets_universe_limits(price, liquidity)):continue
        volatility=float(((high-low)/close.replace(0,float("nan"))).tail(20).mean())
        momentum=float(price/close.iloc[-21]-1)
        if not math.isfinite(volatility) or not math.isfinite(momentum):continue
        # Ranking is not a probability or order signal.
        score=round(100*(0.45*min(volatility/0.08,1)+
                         0.35*max(0,min((momentum+0.10)/0.30,1))+
                         0.20*min(liquidity/50_000_000,1)),2)
        ranked.append({"ticker":ticker,"price":round(price,2),
          "avg_dollar_volume_15d":round(liquidity),
          "avg_intraday_range_pct_20d":round(volatility*100,2),
          "return_20d_pct":round(momentum*100,2),"rank_score":score})
    return sorted(ranked,key=lambda x:(-x["rank_score"],x["ticker"]))
def historical_extremes(frame):
    highs = pd.to_numeric(frame["High"], errors="coerce").dropna()
    lows = pd.to_numeric(frame["Low"], errors="coerce").dropna()
    result = {}
    for label, values, index_method in (("high", highs, "idxmax"), ("low", lows, "idxmin")):
        values = values[values.map(math.isfinite) & (values > 0)]
        if not values.empty:
            date = getattr(values, index_method)()
            result[label] = {"price": float(values.loc[date]), "month": date.strftime("%Y-%m")}
    return result


def research_profile(ticker, daily, cached, today):
    profile = dict(cached)
    if profile.get("research_as_of") == today:
        return profile
    stock = yf.Ticker(ticker)
    try:
        if not profile.get("name") or not profile.get("industry"):
            info = stock.get_info()
            profile["name"] = info.get("longName") or profile.get("name")
            profile["industry"] = info.get("industry") or profile.get("industry")
    except Exception:
        pass
    try:
        cutoff = pd.Timestamp(daily.index.max()) - pd.Timedelta(weeks=52)
        profile["range_52_week"] = historical_extremes(daily.loc[daily.index >= cutoff])
        lifetime = stock.history(period="max", interval="1mo", auto_adjust=True, timeout=8)
        if not lifetime.empty:
            profile["range_available_history"] = historical_extremes(lifetime)
            profile["history_start"] = lifetime.index.min().strftime("%Y-%m")
            profile["history_as_of"] = today
    except Exception:
        pass
    try:
        # Use completed earnings announcements with actual and estimated EPS.
        earnings = stock.get_earnings_dates(limit=12)
        quarters = []
        for date, row in earnings.sort_index(ascending=False).iterrows():
            actual, estimate = float(row["Reported EPS"]), float(row["EPS Estimate"])
            if math.isfinite(actual) and math.isfinite(estimate):
                quarters.append({"reported_on": date.strftime("%Y-%m-%d"),
                                 "actual_eps": actual, "estimated_eps": estimate})
            if len(quarters) == 4:
                break
        if quarters:
            profile["quarterly_eps"] = quarters
    except Exception:
        pass
    profile["research_as_of"] = today
    return profile


def screening_config():
    return dict(source="alpaca_us_equity", sessions=LIQUIDITY_SESSIONS,
                min_dollar_volume=MIN_AVERAGE_DOLLAR_VOLUME, iex_10=3000000, iex_15=2000000)


def current_rotation(previous, now):
    if not isinstance(previous, dict) or previous.get("screening") != screening_config():
        return False
    try:
        generated = datetime.fromisoformat(previous["generated_at"].replace("Z", "+00:00"))
        names = previous["tickers"]
        return (generated.tzinfo is not None and generated <= now and generated.date() == now.date()
                and isinstance(names, list) and 15 <= len(names) == len(set(names))
                and all(map(valid_symbol, names)))
    except (KeyError, ValueError, TypeError, AttributeError):
        return False


def daily_batches(names, days, feed, now, size):
    from intraday_execute import api
    end = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for offset in range(0, len(names), size):
        batch = names[offset:offset+size]
        params = dict(symbols=",".join(batch), timeframe="1Day", feed=feed, limit=10000,
                      start=(end-timedelta(days=days)).isoformat(), end=(end-timedelta(seconds=1)).isoformat(),
                      adjustment="raw" if feed=="iex" else "split")
        staged = {}
        try:
            for _ in range(10):
                page = api("/v2/stocks/bars", params)
                for symbol, rows in (page.get("bars") or {}).items():
                    if symbol in batch:
                        staged.setdefault(symbol, []).extend(rows)
                if not page.get("next_page_token"):
                    break
                params["page_token"] = page["next_page_token"]
            else:
                raise ValueError("Pagination incomplete")
        except (OSError, ValueError, RuntimeError) as exc:
            print(feed, "history batch unavailable", type(exc).__name__, len(batch))
            continue
        yield from staged.items()


def screen_iex(names, now):
    from intraday_execute import participation_checks
    selected = []
    covered = 0
    for symbol, rows in daily_batches(names, 35, "iex", now, 250):
        try:
            ordered = sorted({b["t"][:10]:b for b in rows}.items())[-15:]
            if len(ordered)<15 or (now.date()-datetime.fromisoformat(ordered[-1][0]).date()).days>5:
                continue
            values = [float(b["c"])*float(b["v"]) for _,b in ordered]
            if not all(math.isfinite(v) and v>=0 for v in values):
                continue
            covered += 1
            if all(participation_checks(1, sum(values)/15, sum(values[-10:])/10).values()):
                selected.append(symbol)
        except (TypeError, KeyError, ValueError):
            continue
    return sorted(set(selected)), covered


def historical_frames(names, now):
    """Completed sessions only. Cache within this Actions runner, never in Git."""
    import hashlib
    cache = None
    if os.getenv("RUNNER_TEMP"):
        key = hashlib.sha256(json.dumps([str(now.date()), names]).encode()).hexdigest()
        cache = Path(os.environ["RUNNER_TEMP"])/("swing-daily-"+key+".json")
    if cache and cache.exists():
        raw = json.loads(cache.read_text())
    else:
        raw = dict(daily_batches(names, 205, "sip", now, 60))
        if cache and raw:
            cache.write_text(json.dumps(raw))
    frames = {}
    for symbol, rows in raw.items():
        try:
            frame=pd.DataFrame(rows)
            frame.index=pd.to_datetime(frame["t"],utc=True).dt.tz_localize(None)
            frames[symbol]=frame[["o","h","l","c","v"]].set_axis(
                ["Open","High","Low","Close","Volume"],axis=1).dropna().sort_index()
        except (KeyError, ValueError, TypeError):
            continue
    missing=[t for t in names if t not in frames]
    for offset in range(0,len(missing),60):
        batch=missing[offset:offset+60]
        try:
            data=yf.download(batch,period="6mo",interval="1d",auto_adjust=True,
                             progress=False,group_by="ticker",threads=8,timeout=6)
            for ticker in batch:
                if ticker in data.columns.get_level_values(0):
                    df=data[ticker].dropna()
                    frames[ticker]=df[df.index.date < now.date()]
        except Exception as exc:
            print("Fallback history unavailable:",type(exc).__name__)
    return frames


def main(if_needed=False):
    from alpaca_paper import request, active_equity
    now=datetime.now(timezone.utc)
    try:
        previous=json.loads(OUT.read_text())
    except (OSError,ValueError):
        previous={}
    if if_needed and current_rotation(previous,now):
        return
    assets=request("GET","/v2/assets?status=active&asset_class=us_equity")
    directory={a["symbol"]:a.get("name") for a in assets if active_equity(a)}
    names=sorted(t for t in directory if valid_symbol(t))
    liquid, covered=screen_iex(names,now)
    data=historical_frames(liquid,now)
    selected=choose(data)
    if len(selected)<15 or len(data)<len(liquid)*.8:
        raise RuntimeError("Incomplete market history; retaining previous vetted rotation")
    tickers=[x["ticker"] for x in selected]
    metadata=previous.get("company_metadata",{})
    for t in tickers:
        metadata.setdefault(t,{}).setdefault("name",directory[t] or t)
    result=dict(generated_at=now.isoformat(),screening=screening_config(),
        selection_method="Active tradable US equities, no price band. IEX $3M/10 and $2M/15, consolidated $4M/15.",
        pool_size=len(directory), supported_symbols=len(names), iex_covered=covered,
        iex_liquid=len(liquid), history_count=len(data), tickers=tickers,
        candidates=selected,company_metadata=metadata,errors=[])
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(result,indent=2)+"\n")
    print("Tradable, IEX coverage, liquid, selected:",len(directory),covered,len(liquid),len(tickers))


if __name__=="__main__":main("--if-needed" in sys.argv)
