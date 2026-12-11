"""Publish bounded, credential-free Trading Radar scan and order activity history."""
import json
from pathlib import Path
from datetime import datetime,timezone
p=Path("docs/data")
def read(name,default):
    try:return json.loads((p/name).read_text())
    except (OSError,ValueError):return default
signals=read("intraday_signals.json",{})
paper=read("alpaca_paper.json",{})
history=read("trading_activity.json",[])
if not isinstance(history,list):history=[]
rows=signals.get("signals",[])
qualified=[x.get("ticker") for x in rows if x.get("qualified")]
rejected=sorted((x for x in rows if not x.get("qualified")),key=lambda x:(len(x.get("rejection_reasons",[])),abs(float(x.get("rvol",0))-1.2)))[:10]
same_scan = (bool(signals.get("generated_at")) and paper.get("scan_type") == "intraday"
             and paper.get("signal_scan_at") == signals["generated_at"])
orders = [{"ticker": order["ticker"], "qty": order["qty"]}
          for order in paper.get("orders_submitted_this_run", [])] if same_scan else None
decisions = {row["ticker"]: row.get("held_at_scan")
             for row in paper.get("execution_diagnostics", {}).get("candidate_decisions", [])} if same_scan else {}
owned = [ticker for ticker in qualified if decisions.get(ticker) is True]
new = [ticker for ticker in qualified if decisions.get(ticker) is False]
ownership_known = len(owned) + len(new) == len(qualified)
entry={"timestamp":signals.get("generated_at",datetime.now(timezone.utc).isoformat()),
       "evaluated":len(rows),"qualified":qualified,
       "closest":[{"ticker":x.get("ticker"),"price":x.get("price"),"rvol":x.get("rvol"),
                   "failed":x.get("rejection_reasons",[])} for x in rejected],
       "orders_submitted":orders,
       "qualified_owned": owned if ownership_known else None,
       "qualified_new": new if ownership_known else None,
       "reason":"No stocks passed all entry filters" if not qualified else
                ("Qualified stocks found; check execution and risk controls" if not orders else "Paper orders submitted")}
if not history or history[-1].get("timestamp")!=entry["timestamp"]:
    history.append(entry)
(p/"trading_activity.json").write_text(json.dumps(history[-500:],indent=2)+"\n")
print("Activity recorded:",entry["evaluated"],"evaluated,",len(qualified),"qualified,",len(orders) if orders is not None else "unknown","orders in matching paper snapshot")
