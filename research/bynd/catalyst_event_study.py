"""Read-only BYND pre-catalyst acceleration event study. No broker or trading actions.

Inputs: daily CSV with date,open,high,low,close,volume, plus event date.
Outputs: descriptive event-relative windows and conditional scenario flags.
No calibrated squeeze probabilities; no lookahead in pre-event flags.
"""
import argparse
import json
from pathlib import Path
import pandas as pd

def study(daily, event_date, baseline_sessions=20):
    required={"date","open","high","low","close","volume"}
    if not required.issubset(daily.columns):
        raise ValueError("Missing columns: "+", ".join(sorted(required-set(daily.columns))))
    x=daily.copy()
    x["date"]=pd.to_datetime(x["date"]).dt.normalize()
    x=x.sort_values("date")
    if x["date"].duplicated().any():
        raise ValueError("Duplicate session dates")
    for c in required-{"date"}:
        x[c]=pd.to_numeric(x[c],errors="raise")
    if x[list(required-{"date"})].isna().any().any() or (x[["open","high","low","close"]]<=0).any().any() or (x["volume"]<0).any():
        raise ValueError("Invalid prices or volume")
    if (x["high"]<x[["open","close","low"]].max(axis=1)).any() or (x["low"]>x[["open","close"]].min(axis=1)).any():
        raise ValueError("Inconsistent OHLC")
    event=pd.Timestamp(event_date).normalize()
    if event not in set(x["date"]):
        return {"status":"not_evaluable","reason":"Event date not in observed sessions; do not substitute calendar days.","event_date":str(event.date())}
    event_i=int(x.index.get_indexer_for(x.index[x["date"]==event][0])) if False else int(x["date"].tolist().index(event))
    # Trading-session offsets, not calendar-day offsets.
    rows=[]
    for i in range(max(0,event_i-5),min(len(x),event_i+2)):
        r=x.iloc[i]
        history=x.iloc[max(0,i-baseline_sessions):i]
        prior=x.iloc[i-1] if i else None
        volume_ratio=float(r["volume"]/history["volume"].median()) if len(history)>=10 and history["volume"].median()>0 else None
        rows.append({"offset_sessions":i-event_i,"date":str(r["date"].date()),
                     "close":round(float(r["close"]),4),"volume":int(r["volume"]),
                     "return_from_previous_close_pct":round(100*(r["close"]/prior["close"]-1),3) if prior is not None else None,
                     "volume_vs_prior_median":round(volume_ratio,3) if volume_ratio is not None else None})
    pre=x.iloc[max(0,event_i-5):event_i]
    if len(pre)<5:
        return {"status":"not_evaluable","reason":"Five complete pre-event sessions required","event_date":str(event.date()),"observations":rows}
    before=x.iloc[event_i-6] if event_i>=6 else None
    pre_return=float(pre.iloc[-1]["close"]/before["close"]-1) if before is not None else None
    pre_vol=[r["volume_vs_prior_median"] for r in rows if -5<=r["offset_sessions"]<=-1 and r["volume_vs_prior_median"] is not None]
    rising_volume=len(pre_vol)>=3 and pre_vol[-1]>pre_vol[0]
    # These are descriptive, pre-registered heuristics, not a statistical forecast.
    early=pre_return is not None and pre_return>=.10 and rising_volume
    friday=x.iloc[event_i]
    friday_ret=float(friday["close"]/pre.iloc[-1]["close"]-1)
    friday_ratio=next((r["volume_vs_prior_median"] for r in rows if r["offset_sessions"]==0),None)
    friday_acceleration=friday_ret>=.08 and friday_ratio is not None and friday_ratio>=2
    failed=pre_return is not None and pre_return>0 and friday_ret<=-.05
    return {"status":"descriptive_scenarios_only","event_date":str(event.date()),
            "baseline_sessions":baseline_sessions,"observations":rows,
            "pre_event_five_session_return_pct":round(pre_return*100,3) if pre_return is not None else None,
            "event_day_return_pct":round(friday_ret*100,3),
            "scenarios":{"early_acceleration_observed":early,
                         "event_day_acceleration_observed":friday_acceleration,
                         "event_day_reversal_observed":failed},
            "limitations":["Thresholds are research hypotheses, not calibrated probabilities.",
                           "Daily bars cannot establish short covering, dealer hedging, or manipulation.",
                           "Event-day scenario requires a completed event session.",
                           "Compare against multiple historical events before treating flags as predictive."]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--daily-csv",required=True)
    p.add_argument("--event-date",default="2026-12-11")
    p.add_argument("--output",default="research/bynd/results/catalyst_event_study.json")
    args=p.parse_args()
    result=study(pd.read_csv(args.daily_csv),args.event_date)
    out=Path(args.output);out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({"status":result["status"],"output":str(out)}))
if __name__=="__main__":
    main()
