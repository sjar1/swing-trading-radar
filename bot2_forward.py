"""December 2026 observation window. No broker calls or execution handoff."""
from datetime import datetime, time, timedelta
from pathlib import Path
import json
import os
import intraday_turnover_replay as r
from bot2_validation_report import combined_market, money

# Fixed run 31 research cohort, never used for execution eligibility.
NAMES = """BOX GTLB HIMS PUBM SHAK UPST ACHR AI ALKT AMBA APPS ARRY BBAI BL BRZE CARG CLSK CRNC CRSR DLO DOCN DV EOLS FIVN FLNC FOUR GDRX INOD IOVA KLIC LZ MARA NABL NCNO NVTS OPEN PAYO PD PLUG PRCT PTON QDEL RAMP RIOT RUN RXRX SOUN SPT STNE TDOC TMDX VERX VICR WULF YEXT ZETA""".split()
WINDOW = (17,18,21,22,23,28)
CHECK = (1,2,3,4,7,8,9,10,11,14,15,16)
# Run 31 one-cent simulation through November 30: count and sum of
# normalized exit positions for non-combined and combined conditions.
SEED = ((45,19.23377176015474),(60,25.566960811349098))


def bars(start, end, feed):
    result = {}
    symbols = NAMES + list(r.PROXIES)
    for i in range(0,len(symbols),20):
        group = symbols[i:i+20]
        data = r.history_batch(group,"1Min",start,end,feed)
        for name in group:
            rows = {}
            for bar in data.get(name,[]):
                stamp = datetime.fromisoformat(bar["t"])
                if stamp.tzinfo is None or not start <= stamp <= end or stamp in rows:
                    raise ValueError("Invalid bar window")
                rows[stamp.astimezone(r.NY)] = bar
            result[name] = rows
    return result


def score(c, history):
    risk = c["entry"]-c["stop"]
    span = c["target"]-c["stop"]
    if not 0 < risk < span:
        raise ValueError("Invalid bracket")
    group = combined_market(c["market"])
    n,total = history[group]
    hurdle = (risk+c["cost"]+.01)/span
    c["signal"] = ("missing_market" if not c["market"] else "market_filter" if not group
                   else "payoff_filter" if hurdle>.5+1e-10 else "qualified")
    c["history_count"] = n
    c["adaptive"] = bool(c["market"] and n>=20 and hurdle<=.5+1e-10 and total>n*hurdle)
    return group


def observe(start, now, feed, history):
    close = start + timedelta(minutes=390)
    cutoff = now - timedelta(minutes=20 if feed=="sip" else 0)
    end = min(close,cutoff.replace(second=0,microsecond=0))-timedelta(minutes=1)
    if end<start:
        return dict(status="waiting",rows=[])
    data = bars(start,end,feed)
    indexes = {s:data.pop(s) for s in r.PROXIES}
    available = sum(bool(b) for b in data.values())
    current = sum(end in b for b in data.values())
    complete = cutoff>=close
    record = dict(status="closed" if complete else "partial",through=end.isoformat(),
                  available=available,current=current,rows=[])
    if not available or not all(indexes.values()):
        record["status"]="missing_data"
        return record
    updates = []
    record["trials"]=[]
    record["counts"]=r.Counter()
    for stamp,batch in sorted(r.opportunities(start,data,record["counts"],True).items()):
        if stamp+timedelta(seconds=2)>cutoff:
            continue
        for c in batch:
            c["market"] = r.decision_context(stamp-timedelta(minutes=1),c["symbol"],data,indexes)
            pre,post,status = r.quote_pair(c["symbol"],stamp,feed)
            c["quote_status"] = status
            record["trials" if "trial" in c else "rows"].append(c)
            if not pre:
                c.update(signal="missing_quote",outcome="unscored")
                continue
            c.update(bid=pre["bp"],ask=pre["ap"],original_limit=c["entry"])
            trial = r.penny_trial(c,[])
            if trial:
                c.update(entry=trial["entry"],qty=trial["qty"])
            c["cost"] = max(.02,round(c["ask"]-c["bid"]+.01,6))
            group = score(c,history)
            c.update(r.shadow_result(c,data[c["symbol"]],stamp,post))
            if c["outcome"]=="missing_bar" and not complete:
                c["outcome"]="pending_or_gap"
            if "trial" not in c and "gross_r" in c and c["market"]:
                updates.append((group,(1+c["gross_r"])*(c["entry"]-c["stop"])/(c["target"]-c["stop"])))
    if complete and feed=="sip":
        for group,value in updates:
            history[group][0]+=1
            history[group][1]+=value
    return record


def run(now, check=False):
    if os.environ.get("INTRADAY_PAPER_ORDERS")!="0" or now.tzinfo is None:
        raise ValueError("Read-only mode required")
    now=now.astimezone(r.NY)
    history=[list(x) for x in SEED]
    days={}
    for day in CHECK if check else WINDOW:
        start=datetime(2026,12,day,9,30,tzinfo=r.NY)
        if start.date()>now.date():
            continue
        if not check and start.date()==now.date():
            days[f"{day} IEX"]=observe(start,now,"iex",history)
        days[f"{day} SIP"]=observe(start,now,"sip",history)
    return dict(mode="PAPER_DRY_RUN",orders_submitted=0,as_of=now.isoformat(),
                window="December cross-check" if check else "December forward test",
                days=days,history=history)


def dashboard(result):
    out=["## Bot 2 · "+result["window"],"",result["as_of"],
         "", "Read-only simulations using the December 16 research list. IEX uses completed bars available at scan time. SIP trails by 20 minutes. The feeds overlap and should never be added together.",
         "", "Fresh counts symbols with a bar at the cutoff. Net covers completed qualified outcomes only. A dash means none. Adaptive is a separate comparison using prior closed SIP days rebuilt on each run.",
         "", "| Dec | State | Fresh | Qualified | Closed | Net | Adaptive signals |",
         "|---|---|---:|---:|---:|---:|---:|"]
    for key,d in result["days"].items():
        q=[c for c in d["rows"] if c["signal"]=="qualified"]
        closed=[c for c in q if "net" in c]
        net=money(sum(round(c["net"]*100) for c in closed)) if closed else "—"
        out.append(f"| {key} | {d['status']} | {d.get('current',0)}/{len(NAMES)} | {len(q)} | {len(closed)} | {net} | {sum(bool(c.get('adaptive')) for c in d['rows'])} |")
    out += ["","### Entry checks","","Counts show how many setups survived each successive check. SIP and IEX are separate. Days are rebuilt from the open on every scan.","",
            "| Dec | Pattern | Pressure | Bars | Risk | Breakout | Confirmed | Scored or skipped |",
            "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for key,d in result["days"].items():
        counts=d.get("counts",{})
        cells=" | ".join(str(counts.get(k,0)) for k in ("pattern","pressure","coverage","risk","breakout","confirmation"))
        out.append(f"| {key} | {cells} | {len(d['rows'])} |")
    out += ["", "### Decisions", "", "| Session | Symbol | Filter | Simulated outcome |", "|---|---|---|---|"]
    for key,d in result["days"].items():
        for c in d["rows"]:
            out.append(f"| {key} | {c['symbol']} | {c['signal']} | {c['outcome']} |")
    out += ["","### Read-only alternatives", "",
            "Additional candidates only. Coverage tests a single older gap or a slightly thinner opening with 23 continuous recent bars. Breakout requires two of three checks plus a close above resistance. Second minute waits for a stronger close with all checks, holding resistance throughout. Alternatives can overlap and retain follow-through and risk checks. Trial outcomes never train the baseline.",
            "", "| Feed | Change | Extra | Qualified | Closed | Net |","|---|---|---:|---:|---:|---:|"]
    for feed in ("IEX","SIP"):
        sessions=[d for k,d in result["days"].items() if k.endswith(feed)]
        if not sessions:
            continue
        for label in ("coverage","breakout","both","second_minute"):
            rows=[c for d in sessions for c in d.get("trials",[]) if c["trial"]==label]
            q=[c for c in rows if c["signal"]=="qualified"]
            v=[round(c["net"]*100) for c in q if "net" in c]
            out.append(f"| {feed} | {label} | {len(rows)} | {len(q)} | {len(v)} | {money(sum(v)) if v else '—'} |")
    out += ["","### Baseline rejections", "", "| Feed | First bar failure or failed breakout checks | Count |","|---|---|---:|"]
    for feed in ("IEX","SIP"):
        totals=r.Counter()
        for key,d in result["days"].items():
            if key.endswith(feed):
                totals.update(d.get("counts",{}))
        for reason,n in totals.most_common():
            if reason.startswith(("bars_","failed_")) and reason!="bars_recovered":
                out.append(f"| {feed} | {reason.replace('_',' ')} | {n} |")
    return "\n".join(out)


if __name__=="__main__":
    result=run(datetime.now(r.NY),os.getenv("CROSS_CHECK")=="true")
    path=Path("docs/data/bot2_forward.json")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,sort_keys=True))
    print(dashboard(result))
    if not result["days"] or any(d["status"]=="missing_data" for d in result["days"].values()):
        raise ValueError("Incomplete observation window")
