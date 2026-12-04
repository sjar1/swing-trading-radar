"""Leakage-safe pre-event BYND monitoring and historical event comparison.

Daily observations are strictly completed sessions; no orders or broker connections.
"""
import argparse
import json
from pathlib import Path
import pandas as pd

def normalize(frame):
    needed={"date","open","high","low","close","volume"}
    if not needed.issubset(frame.columns):
        raise ValueError("Missing daily OHLCV columns: "+str(sorted(needed-set(frame.columns))))
    x=frame.copy()
    x["date"]=pd.to_datetime(x["date"],errors="raise").dt.normalize()
    x=x.sort_values("date").reset_index(drop=True)
    if x["date"].duplicated().any(): raise ValueError("Duplicate dates")
    for c in needed-{"date"}: x[c]=pd.to_numeric(x[c],errors="raise")
    if x[list(needed-{"date"})].isna().any().any() or (x[["open","high","low","close"]]<=0).any().any() or (x["volume"]<0).any():
        raise ValueError("Invalid daily values")
    if (x["high"]<x[["open","close","low"]].max(axis=1)).any() or (x["low"]>x[["open","close"]].min(axis=1)).any():
        raise ValueError("Inconsistent daily OHLC")
    return x

def monitor(frame,event_date,as_of=None):
    x=normalize(frame)
    event=pd.Timestamp(event_date).normalize()
    cutoff=pd.Timestamp(as_of).normalize() if as_of else x["date"].max()
    if cutoff>=event: raise ValueError("Pre-event monitor requires as_of before event date")
    observed=x[(x["date"]<=cutoff)&(x["date"]<event)]
    if observed.empty:return {"status":"not_evaluable","reason":"No completed pre-event sessions"}
    latest=observed.iloc[-1]
    prev=observed.iloc[-2] if len(observed)>1 else None
    prior=observed.iloc[:-1].tail(20)
    # Do not use latest session to construct its own volume baseline.
    ratio=float(latest["volume"]/prior["volume"].median()) if len(prior)>=10 and prior["volume"].median()>0 else None
    five=observed.tail(5)
    anchor=observed.iloc[-6] if len(observed)>=6 else None
    ret=float((latest["close"]/anchor["close"]-1)*100) if anchor is not None else None
    high_break=bool(latest["close"]>prior["high"].max()) if len(prior)>=10 else None
    prev_close=float(prev["close"]) if prev is not None else None
    day_change=float((latest["close"]/prev_close-1)*100) if prev_close else None
    # Only completed sessions. Thresholds are hypotheses, not probabilities.
    signals={"volume_expansion":ratio>=2 if ratio is not None else None,
             "ten_session_high_break":high_break,
             "five_session_gain_ge_10pct":ret>=10 if ret is not None else None}
    return {"status":"descriptive_pre_event","event_date":str(event.date()),
            "as_of":str(latest["date"].date()),
            "calendar_days_to_event":int((event-latest["date"]).days),
            "last_close":round(float(latest["close"]),4),
            "last_daily_change_pct":round(day_change,3) if day_change is not None else None,
            "five_session_return_pct":round(ret,3) if ret is not None else None,
            "last_volume":int(latest["volume"]),
            "volume_vs_prior_20_session_median":round(ratio,3) if ratio is not None else None,
            "signals":signals,
            "evidence_count":sum(v is True for v in signals.values()),
            "interpretation":"Descriptive evidence count only; NOT a squeeze probability or a trade signal.",
            "quality":{"completed_sessions":len(observed),"volume_baseline_sessions":len(prior),
                       "as_of_is_observed_session":bool(latest["date"]==cutoff)},
            "note":"Historical daily prices must be consistently split-adjusted; event date must be verified independently."}

def compare_events(frame,event_dates,as_of=None):
    x=normalize(frame)
    output=[]
    for date in event_dates:
        event=pd.Timestamp(date).normalize()
        before=x[x["date"]<event]
        after=x[x["date"]>=event]
        if as_of is not None:after=after[after["date"]<=pd.Timestamp(as_of).normalize()]
        if len(before)<6 or after.empty:
            output.append({"event_date":str(event.date()),"status":"insufficient_observations"})
            continue
        baseline=before.iloc[-6]
        pre=before.iloc[-1]
        event_row=after.iloc[0]
        if event_row["date"]!=event:
            output.append({"event_date":str(event.date()),"status":"missing_event_session"})
            continue
        output.append({"event_date":str(event.date()),"status":"observed",
                       "pre_five_session_return_pct":round(100*(pre["close"]/baseline["close"]-1),3),
                       "event_session_return_pct":round(100*(event_row["close"]/pre["close"]-1),3),
                       "event_session_volume":int(event_row["volume"])})
    return {"status":"historical_descriptive_only","events":output,
            "note":"Events must be independently sourced and selected before evaluating outcomes; this is not a calibrated backtest."}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--daily-csv",required=True)
    parser.add_argument("--event-date",default="2026-12-11")
    parser.add_argument("--as-of")
    parser.add_argument("--historical-events-csv",help="Optional CSV with event_date column")
    parser.add_argument("--output",default="research/bynd/results/catalyst_pre_event.json")
    args=parser.parse_args()
    data=pd.read_csv(args.daily_csv)
    result=monitor(data,args.event_date,args.as_of)
    if args.historical_events_csv:
        events=pd.read_csv(args.historical_events_csv)
        if "event_date" not in events:raise ValueError("Missing event_date column")
        result["historical_comparison"]=compare_events(data,events["event_date"].tolist(),args.as_of)
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"status":result["status"],"output":str(path)}))
if __name__=="__main__":main()
