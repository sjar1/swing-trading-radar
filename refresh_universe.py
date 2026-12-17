"""Daily, rules-based universe rotation for PAPER-only Trading Radar.

Ranks all eligible stocks by volatility, momentum and liquidity from a transparent
curated candidate pool. Does not place orders. Falls back to previous verified
universe on data outages; never invents missing market data.
"""
import json, math, os, sys
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
from swing_universe_limits import LIQUIDITY_SESSIONS, POOL, MIN_PRICE, MAX_PRICE, MIN_AVERAGE_DOLLAR_VOLUME, meets_universe_limits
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
    return {"symbols": sorted(set(POOL)), "min_price": MIN_PRICE, "max_price": MAX_PRICE,
            "sessions": LIQUIDITY_SESSIONS, "min_dollar_volume": MIN_AVERAGE_DOLLAR_VOLUME}


def current_rotation(previous, now):
    if not isinstance(previous, dict) or previous.get("screening") != screening_config():
        return False
    try:
        generated = datetime.fromisoformat(previous["generated_at"].replace("Z", "+00:00"))
        tickers = previous["tickers"]
        return (isinstance(tickers, list) and 15 <= len(tickers) == len(set(tickers))
                and set(tickers).issubset(POOL) and generated.tzinfo is not None
                and generated.astimezone(timezone.utc).date() == now.date() and generated <= now)
    except (AttributeError, KeyError, TypeError, ValueError):
        return False


def main(if_needed=False):
    previous=None
    if OUT.exists():
        try:previous=json.loads(OUT.read_text())
        except (ValueError,OSError):pass
    if if_needed and current_rotation(previous, datetime.now(timezone.utc)):
        print("Current rotation:", len(previous["tickers"]), "of", len(set(POOL)))
        return
    data={};errors=[]
    if if_needed:
        # Avoid serial downloads or profile lookups in the five-minute workflow.
        batch=yf.download(list(dict.fromkeys(POOL)),period="6mo",interval="1d",
                          auto_adjust=True,progress=False,group_by="ticker",threads=8)
    for ticker in dict.fromkeys(POOL):
        try:
            df=(batch[ticker].dropna(subset=["High","Low","Close","Volume"]) if if_needed else
                yf.download(ticker,period="1y",interval="1d",auto_adjust=True,progress=False,threads=False))
            if isinstance(df.columns,pd.MultiIndex):df.columns=df.columns.get_level_values(0)
            if df.empty:raise ValueError("empty history")
            # Drop current unfinished session to avoid ranking from partial data.
            if df.index[-1].date()>=datetime.now(timezone.utc).date():df=df.iloc[:-1]
            data[ticker]=df
        except Exception as exc:errors.append(ticker+": "+type(exc).__name__)
    selected=choose(data)
    # Prevent a transient provider outage from shrinking the universe.
    if len(selected)<15:
        if previous and len(previous.get("tickers",[]))>=15:
            print("Insufficient validated market data; retaining prior universe")
            return
        raise RuntimeError("Only "+str(len(selected))+" candidates validated; refusing universe rotation")
    company_metadata = dict((previous or {}).get("company_metadata", {}))
    today = datetime.now(timezone.utc).date().isoformat()
    tickers = [row["ticker"] for row in selected]
    if not if_needed:
        with ThreadPoolExecutor(max_workers=6) as pool:
            profiles = pool.map(lambda ticker: research_profile(
                ticker, data[ticker], company_metadata.get(ticker, {}), today), tickers)
            company_metadata.update(zip(tickers, profiles))
    result={"generated_at":datetime.now(timezone.utc).isoformat(),
      "selection_method":(f"Curated candidate pool; price ${MIN_PRICE:.2f}–${MAX_PRICE:.2f}; "
        f"{LIQUIDITY_SESSIONS}-session dollar volume >= ${MIN_AVERAGE_DOLLAR_VOLUME:,}; range/return/liquidity ranking"),
      "tickers":[x["ticker"] for x in selected],"candidates":selected,
      "company_metadata":company_metadata,
      "screening":screening_config(),"pool_size":len(set(POOL)),"errors":errors}
    OUT.parent.mkdir(parents=True,exist_ok=True)
    OUT.write_text(json.dumps(result,indent=2)+"\n")
    print("Universe refreshed:",len(selected),"of",len(set(POOL)),"candidates;",len(errors),"data errors")
if __name__=="__main__":main("--if-needed" in sys.argv)
