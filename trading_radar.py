"""Signals-only trading radar. Research/paper trading, not investment advice."""
from swing_risk_limit import TRADE_RISK_FRACTION
import argparse, json, math, os
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
from swing_universe_limits import LIQUIDITY_SESSIONS, meets_universe_limits
import yfinance as yf

DEFAULT_UNIVERSE = os.getenv("RADAR_TICKERS", "GME,AMC,PLTR,SOFI,HOOD,RKLB,IONQ,UPST,LCID,RIVN,ACHR,JOBY,OPEN,CHPT,QS,BLNK,EVGO,LYFT,GRAB,NU,AFRM,DKNG,HIMS,PATH,AI,SOUN,BBAI,CLSK,MARA,RIOT").split(",")
OUT = Path("docs/data")
def current_universe():
    """Use the most recent vetted rotation; fall back to fixed universe."""
    if os.getenv("RADAR_TICKERS"):
        return [t.strip().upper() for t in os.environ["RADAR_TICKERS"].split(",") if t.strip()]
    try:
        payload=json.loads((OUT/"universe.json").read_text())
        generated=datetime.fromisoformat(payload["generated_at"].replace("Z","+00:00"))
        if generated.tzinfo and 0<=(datetime.now(timezone.utc)-generated).total_seconds()<=7*86400:
            names=payload.get("tickers",[])
            if 15<=len(names)<=30 and all(isinstance(t,str) and t.isascii() and t.isalpha() and 1<=len(t)<=5 for t in names):
                return list(dict.fromkeys(names))
    except (OSError,ValueError,KeyError,TypeError):pass
    return DEFAULT_UNIVERSE
UNIVERSE = current_universe()
def indicators(df):
    d=df.copy()
    c=d["Close"]; v=d["Volume"]
    for n in (10,20,50): d[f"ema{n}"]=c.ewm(span=n,adjust=False).mean()
    delta=c.diff(); up=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()
    down=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
    d["rsi"]=100-100/(1+up/down.replace(0,1e-10))
    prev=c.shift()
    tr=pd.concat([(d.High-d.Low),(d.High-prev).abs(),(d.Low-prev).abs()],axis=1).max(axis=1)
    d["atr"]=tr.ewm(alpha=1/14,adjust=False).mean()
    d["rvol"]=v/v.rolling(20).mean()
    d["high10"]=d.High.shift(1).rolling(10).max()
    d["high20"]=d.High.shift(1).rolling(20).max()
    macd=c.ewm(span=12,adjust=False).mean()-c.ewm(span=26,adjust=False).mean()
    d["macdh"]=macd-macd.ewm(span=9,adjust=False).mean()
    return d

def five_session_upside(bars):
    """Median upside to the highest high in the next five completed sessions."""
    closes = list(bars.Close.tail(65))
    highs = list(bars.High.tail(65))
    moves = []
    for index in range(len(closes) - 5):
        close = float(closes[index])
        future = [float(high) for high in highs[index + 1:index + 6]]
        if close > 0 and all(math.isfinite(value) and value > 0 for value in [close, *future]):
            moves.append(max(0.0, max(future) / close - 1))
    if len(moves) < 30:
        return None
    moves.sort()
    middle = len(moves) // 2
    return moves[middle] if len(moves) % 2 else (moves[middle - 1] + moves[middle]) / 2


def position(entry, stop, equity=5000, risk_fraction=float(TRADE_RISK_FRACTION)):
    if entry<=0 or stop<0 or stop>=entry: return {"shares":0,"risk":0}
    shares=max(0,math.floor(min(equity*risk_fraction/(entry-stop),equity*.25/entry)))
    return {"shares":shares,"cost":round(shares*entry,2),"risk":round(shares*(entry-stop),2),"target_3r":round(entry+3*(entry-stop),2)}

def evaluate(ticker, history, short_interest=None, days_to_cover=None, catalyst=False):
    return evaluate_indicators(ticker, indicators(history), short_interest, days_to_cover, catalyst)


def evaluate_indicators(ticker, d, short_interest=None, days_to_cover=None, catalyst=False,
                        *, relaxed_breakout=True):
    if len(d)<65: return None
    x=d.iloc[-1]; price=float(x.Close); dollar_vol=float((d.Close*d.Volume).tail(LIQUIDITY_SESSIONS).mean())
    if not (meets_universe_limits(price, dollar_vol)): return None
    trend=price>x.ema20 and price>x.ema50
    # Faster PAPER entry: moderate-volume 10-day breakout or 20-day breakout.
    breakout20 = price > x.high20
    breakout10 = price > x.high10 and x.rvol >= (1.4 if relaxed_breakout else 1.5)
    momentum = trend and (breakout20 or breakout10) and x.rvol >= 1.2 and 52 <= x.rsi <= 76 and x.macdh > 0
    squeeze=(price>x.ema20 and price>x.high10 and x.rvol>=3 and 60<=x.rsi<=80
             and short_interest is not None and short_interest>=.15
             and days_to_cover is not None and days_to_cover>=3)
    reversal=(price>x.ema20 and price>x.high10 and x.rvol>=1.5 and 45<=x.rsi<=65 and catalyst)
    # Pullback: established rising trend, recent test of EMA20, then a
    # completed-session recovery. Require meaningful volume and bounded RSI.
    prior=d.iloc[-2]
    recent=d.iloc[-6:-1]
    pullback_checks={
        "trend": bool(price>x.ema20>x.ema50 and x.ema20>prior.ema20),
        "recent_ema20_test": bool((recent.Low<=recent.ema20*1.015).any()),
        "recovery": bool(price>float(prior.Close) and price>float(x.Open)),
        "relative_volume": bool(x.rvol>=0.9),
        "rsi": bool(45<=x.rsi<=72),
        "macd": bool(x.macdh>0),
        "atr": bool(math.isfinite(float(x.atr)) and x.atr>0 and x.atr/price<=0.08),
    }
    pullback=all(pullback_checks.values())
    modes=[("squeeze",squeeze,2.5),("reversal",reversal,1.75),
           ("momentum",momentum,1.6),("momentum_pullback",pullback,1.3)]
    selected=next(((name,mult) for name,ok,mult in modes if ok),None)
    # Transparent ranking heuristic; not a probability.
    volume_pts=0 if x.rvol<1.5 else 8 if x.rvol<1.75 else 14 if x.rvol<3 else 20
    if relaxed_breakout and selected and selected[0] == "momentum" and breakout10 and not breakout20:
        volume_pts = max(8, volume_pts)
    raw={"trend":25 if trend else 8 if price>x.ema20 else 0,
         "volume":volume_pts,"short":20 if squeeze else 10 if short_interest is not None and short_interest>=.15 else 0,
         "breakout":15 if price>x.high20 else 10 if price>x.high10 else 0,
         "catalyst":15 if catalyst else 0,"market":5 if trend else 0}
    if selected and selected[0]!="squeeze" and selected[0]!="momentum_pullback":
        score=round(100*(sum(raw.values())-raw["short"])/80)
    else: score=sum(raw.values())
    if selected and selected[0]=="momentum_pullback":
        score=round(min(100,65+min(15,max(0,(float(x.rvol)-0.9)*20))+min(10,max(0,(float(x.rsi)-48)/2))))
    score=min(100,score)
    minimum_score = 68
    if selected and selected[0] == "momentum":
        # A valid 10-day setup scores 60 before volume or catalyst points.
        minimum_score = 60 if relaxed_breakout and breakout10 and not breakout20 else 62
    momentum_checks={"trend":bool(trend), "breakout":bool(breakout20 or breakout10),
                     "relative_volume":bool(x.rvol>=1.2), "rsi":bool(52<=x.rsi<=76),
                     "macd_positive":bool(x.macdh>0)}
    result={"ticker":ticker,"date":str(d.index[-1].date()),"price":round(price,2),
            "rvol":round(float(x.rvol),2),"rsi":round(float(x.rsi),1),
            "momentum_checks":momentum_checks,
            "pullback_checks":pullback_checks,
            "pullback_rejection_reasons":[name for name,passed in pullback_checks.items() if not passed],
            "momentum_rejection_reasons":[name for name, passed in momentum_checks.items() if not passed],
            "five_session_upside":five_session_upside(d),
            "prior_20d_high":round(float(x.high20),2),
            "score":score,"strategy":selected[0] if selected else "watch",
            "qualified":bool(selected and score >= minimum_score),
            "short_data_verified":short_interest is not None and days_to_cover is not None,
            "catalyst_verified":bool(catalyst)}
    if selected:
        stop=round(price-selected[1]*float(x.atr),2)
        if selected[0]=="momentum_pullback":
            stop=round(min(stop,float(recent.Low.min())-0.1*float(x.atr)),2)
            if stop<=0 or (price-stop)/price>0.10:
                result["qualified"]=False
                result["pullback_rejection_reasons"].append("stop_distance")
        result.update({"entry_limit":round(price*1.01,2),"stop_reference":stop,
                       "sizing_at_close":position(price,stop)})
    return result

def run():
    OUT.mkdir(parents=True,exist_ok=True)
    results=[]; errors=[]
    for ticker in [t.strip().upper() for t in UNIVERSE if t.strip()]:
        try:
            df=yf.download(ticker,period="1y",auto_adjust=True,progress=False)
            if isinstance(df.columns,pd.MultiIndex): df.columns=df.columns.get_level_values(0)
            if df.empty: continue
            # Daily bars can include a partially formed session: never compare
            # its incomplete volume with full-day rolling volume.
            from zoneinfo import ZoneInfo
            market_date=datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York")).date()
            df=df[df.index.date < market_date]
            if df.empty: continue
            item=evaluate(ticker,df)
            if item:
                results.append(item)

        except Exception as exc:
            errors.append(f"{ticker}: {exc}")
            print(f"{ticker}: {exc}")
    results.sort(key=lambda x:x["score"],reverse=True)
    if not results and errors:
        raise RuntimeError("All ticker downloads failed; preserving last good dashboard data: " + "; ".join(errors[:3]))
    rejection_counts={}
    pullback_rejection_counts={}
    strategy_counts={}
    for item in results:
        if item.get("qualified"):
            name=item["strategy"]
            strategy_counts[name]=strategy_counts.get(name,0)+1
        for reason in item.get("pullback_rejection_reasons", []):
            pullback_rejection_counts[reason]=pullback_rejection_counts.get(reason,0)+1
        for reason in item.get("momentum_rejection_reasons", []):
            rejection_counts[reason]=rejection_counts.get(reason,0)+1
    payload={"generated_at":datetime.now(timezone.utc).isoformat(),"momentum_rejection_counts":rejection_counts,"pullback_rejection_counts":pullback_rejection_counts,"qualified_strategy_counts":strategy_counts,"data_policy":"Unverified squeeze/catalyst metrics are never inferred. Scores are research heuristics, not win probabilities.","signals":results,"errors":errors}
    (OUT/"signals.json").write_text(json.dumps(payload,indent=2))
    history=OUT/"history.json"
    old=json.loads(history.read_text()) if history.exists() else []
    old.append({"date":payload["generated_at"][:10],"scores":{x["ticker"]:x["score"] for x in results}})
    # One snapshot per date; retain full history in git.
    bydate={x["date"]:x for x in old}
    history.write_text(json.dumps(list(bydate.values()),indent=2))
    print(f"Saved {len(results)} screened tickers")

if __name__=="__main__":
    p=argparse.ArgumentParser(); p.add_argument("--run",action="store_true"); args=p.parse_args()
    run()
