"""December 2026 to January 2027 observation window. No broker calls or execution handoff."""
from datetime import datetime, time, timedelta
from pathlib import Path
from math import ceil
import json
import os
import intraday_turnover_replay as r
from bot2_validation_report import combined_market, money

# Fixed run 31 research cohort, never used for execution eligibility.
NAMES = """BOX GTLB HIMS PUBM SHAK UPST ACHR AI ALKT AMBA APPS ARRY BBAI BL BRZE CARG CLSK CRNC CRSR DLO DOCN DV EOLS FIVN FLNC FOUR GDRX INOD IOVA KLIC LZ MARA NABL NCNO NVTS OPEN PAYO PD PLUG PRCT PTON QDEL RAMP RIOT RUN RXRX SOUN SPT STNE TDOC TMDX VERX VICR WULF YEXT ZETA""".split()
WINDOW = ([(2026,12,d) for d in (17,18,21,22,23,28,29,30,31)]
          + [(2027,1,d) for d in (4,5,6,7,8,11,12,13,14,15)])
CHECK = (1,2,3,4,7,8,9,10,11,14,15,16)
# Run 31 one-cent simulation through November 30: count and sum of
# normalized exit positions for non-combined and combined conditions.
SEED = ((45,19.23377176015474),(60,25.566960811349098))


def bars(start, end, feed, symbols=None):
    result = {}
    if symbols is None:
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


def coverage(data,start,end,feed):
    """Backfill for observation only. Never substitute a different venue or a synthetic price."""
    minutes=1+int((end-start).total_seconds()//60)
    def counts():
        return dict(current=sum(end in data[s] for s in NAMES),
                    continuous=sum(all(end-timedelta(minutes=i) in data[s] for i in range(23))
                                   for s in NAMES) if minutes>=23 else None,
                    usable=sum(end in data[s] and r.completed_session_bars(
                        {"bars":list(data[s].values())},start,end+timedelta(minutes=1))[1]=="usable"
                        for s in NAMES))
    before=counts()
    missing=[s for s,rows in data.items() if len(rows)<minutes]
    filled={}
    if missing:
        retry=bars(start,end,feed,missing)
        for s in missing:
            extra={ts:b for ts,b in retry[s].items() if ts not in data[s] and start<=ts<=end
                   and not ts.second and not ts.microsecond and b["v"]>0
                   and 0<b["l"]<=min(b["o"],b["c"])<=max(b["o"],b["c"])<=b["h"]}
            if extra:
                data[s]=dict(sorted({**data[s],**extra}.items()))
                filled[s]=[ts.isoformat() for ts in sorted(extra)]
    return dict(before=before,after=counts(),recovered=filled,
                absent=[s for s in NAMES if not data[s]],
                missing_proxy=[s for s in r.PROXIES if end not in data[s]])


def coverage_report(result):
    out=[]
    for key,d in result["days"].items():
        if "coverage_check" not in d:
            continue
        c=d["coverage_check"]
        if not out:
            out=["","### Feed coverage at cutoff","",
                 "The second read only adds missing same-feed bars. Reconstructed signals are research observations. Late data may have been unavailable at decision time.","",
                 "| Session | Fresh before → after | Continuous 23 | Usable before → after | Bars restored | Absent | Missing index bars |",
                 "|---|---|---|---|---|---|---|"]
        a,b=c["before"],c["after"]
        n=sum(map(len,c["recovered"].values()))
        out.append(f"| {key} | {a['current']} → {b['current']} | {b['continuous']} | {a['usable']} → {b['usable']} | {n} | {', '.join(c['absent']) or '—'} | {', '.join(c['missing_proxy']) or '—'} |")
    return out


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


FIRST = ("vwap_reclaim","higher_low","opening_range")
PATTERNS = FIRST + ("failed_breakdown","tight_range")
ALTERNATIVES = PATTERNS + ("retest",)


def setups(bars, vwap, opening):
    """Classify the last completed signal bar without using its confirmation."""
    last, prev = bars[-1], bars[-2]
    price = last["c"]
    if not (10 <= price <= 150 and price>last["o"] and last["h"]>last["l"]
            and price>=last["l"]+.7*(last["h"]-last["l"])):
        return []
    mean = sum(b["v"] for b in bars[-21:-1])/20
    if mean<=0 or last["v"]<1.2*mean or not r.compression_pass("pressure",bars,None):
        return []
    tags = []
    if prev["c"]<=vwap<price and price>prev["h"] and min(b["c"] for b in bars[-6:-1])<vwap:
        tags.append("vwap_reclaim")
    if (price>vwap and max(b["h"] for b in bars[-11:-4])>prev["c"]
            and min(b["l"] for b in bars[-4:-1])>min(b["l"] for b in bars[-16:-6])
            and price>max(b["h"] for b in bars[-4:-1])
            and price>bars[-11]["c"]):
        tags.append("higher_low")
    if opening and prev["c"]<=opening<price and price>vwap:
        tags.append("opening_range")
    floor=min(b["l"] for b in bars[-11:-1])
    if last["l"]<floor and price>prev["h"] and price>floor and price<vwap:
        tags.append("failed_breakdown")
    tight=bars[-6:-1]
    width=max(b["h"] for b in tight)-min(b["l"] for b in tight)
    earlier=sum(b["h"]-b["l"] for b in bars[-21:-6])/15
    if (0<width<=2*earlier and price>max(b["h"] for b in tight)
            and price>vwap and last["v"]>=1.5*mean):
        tags.append("tight_range")
    return tags


def independent(start,data,by_time,counts):
    for symbol,rows in data.items():
        prefix=[]
        volume=dollars=opening=0
        for stamp,bar in sorted(rows.items()):
            if stamp.time()>=time(15,14):
                break
            if stamp<start+timedelta(minutes=15):
                opening=max(opening,bar["h"])
            if len(prefix)>=22 and volume and bar["c"]>prefix[-1]["c"]:
                tags=setups(prefix,dollars/volume,opening if stamp.time()<time(11,0) else None)
                if tags:
                    decision=stamp+timedelta(minutes=1)
                    counts["independent_setup"]+=1
                    signal=r.common_risk(dict(price=prefix[-1]["c"]),prefix)
                    full=prefix+[bar]
                    confirmed=r.follow_through((0,signal),1,full) if signal else None
                    if (confirmed and r.completed_session_bars({"bars":prefix},start,stamp)[1]=="usable"
                            and r.completed_session_bars({"bars":full},start,decision)[1]=="usable"):
                        order=r.plan(confirmed,r.STARTING_EQUITY,r.MAX_EXPOSURE/5)
                        if order:
                            entry=round(confirmed["price"],2)
                            stop=float(order["stop_loss"]["stop_price"])
                            if any(c["symbol"]==symbol for c in by_time.get(decision,[])):
                                counts["overlap"]+=1
                            elif entry>stop:
                                counts["multi_pattern"]+=int(len(tags)>1)
                                by_time.setdefault(decision,[]).append(dict(symbol=symbol,decision=decision.isoformat(),
                                    trial=tags[0],patterns=tags,entry=entry,stop=stop,qty=order["qty"],
                                    target=r.exit_target(entry,stop,None,full,"volatility")))
            prefix.append(bar)
            volume+=bar["v"]
            dollars+=bar["v"]*(bar["h"]+bar["l"]+bar["c"])/3


def retests(start,data,by_time,counts):
    """First valid retest 2–5 minutes after original setup, as an alternative entry."""
    for decision, batch in sorted(by_time.items()):
        for original in list(batch):
            if original.get("trial") not in PATTERNS:
                continue
            name = original["symbol"]
            series = data[name]
            level = series[decision-timedelta(minutes=2)]["c"]
            history = [b for ts,b in sorted(series.items()) if ts < decision]
            for delay in range(2,6):
                when = decision+timedelta(minutes=delay-1)
                bar = series.get(when-timedelta(minutes=1))
                if (when.time()>time(15,14) or not bar or bar["l"]<=original["stop"]
                        or bar["h"]>=original["target"]):
                    break
                history.append(bar)
                if not (bar["l"]<=level<bar["c"]<=original["entry"] and bar["c"]>bar["o"]
                        and bar["v"]>0 and r.compression_pass("pressure",history,None)):
                    continue
                if r.completed_session_bars({"bars":history},start,when)[1]!="usable":
                    break
                if any(c["symbol"]==name for c in by_time.get(when,[])):
                    counts["retest_overlap"]+=1
                    break
                entry=round(bar["c"],2)
                if entry<=original["stop"] or round(entry-original["stop"],6)<.04:
                    break
                by_time.setdefault(when,[]).append(dict(
                    original,decision=when.isoformat(),entry=entry,trial="retest",
                    origin=original["decision"],delay=delay,
                    target=r.exit_target(entry,original["stop"],None,history,"volatility")))
                break


def time_exits(c,series,stamp):
    """Counterfactual time stops use the next open and preserve adverse opening gaps."""
    if "net" not in c and c["outcome"] not in ("missing_bar","pending_or_gap"):
        return
    for minutes in (10,20):
        cutoff = stamp+timedelta(minutes=minutes)
        if "exit_minute" in c and datetime.fromisoformat(c["exit_minute"])<cutoff:
            continue
        if (cutoff.time()>time(15,30) or
                any(stamp+timedelta(minutes=i) not in series for i in range(minutes+1))):
            continue
        price=min(c["target"],series[cutoff]["o"])
        if price<=0:
            continue
        c[f"cap_{minutes}"]=dict(exit_minute=cutoff.isoformat(),outcome="time_limit",
                                  net=round((price-c["entry"]-c["cost"])*c["qty"],2))


def profile(data,start):
    """Separate same-clock, open-to-close moves for each symbol and session."""
    moves={}
    for name,series in data.items():
        if start in series and series[start]["o"]>0:
            moves[name]={t.time():b["c"]/series[start]["o"]-1 for t,b in series.items()}
    return opening_volume(data,start),moves


def annotate(record,current,past):
    if len(past)!=14:
        return
    volumes,moves=current
    ratios={}
    for name,v in volumes.items():
        prior=[p[0].get(name) for p in past]
        if all(prior):
            ratios[name]=14*v/sum(prior)
    ranked=sorted((s for s,v in ratios.items() if v>1),key=lambda s:(-ratios[s],s))[:20]
    record["activity_rank"]=ranked
    for c in record["rows"]+record.get("trials",[]):
        if c["signal"]!="qualified":
            continue
        name=c["symbol"]
        stamp=datetime.fromisoformat(c["decision"]).astimezone(r.NY)
        if stamp.time()<time(9,35):
            continue
        key=(stamp-timedelta(minutes=1)).time()
        earlier=[p[1].get(name,{}).get(key) for p in past]
        move=moves.get(name,{}).get(key)
        if name not in ratios or None in earlier or move is None:
            continue
        noise=sum(abs(v) for v in earlier)/14
        c["context_test"]=dict(volume_ratio=ratios[name],move=move,noise=noise,
            A=name in ranked,R=c["market"]["relative"]>=.01,V=move>noise>0)


def warm(start,feed):
    dates=[]
    day=start
    while len(dates)<14:
        day-=timedelta(days=1)
        if day.weekday()<5 and day.date().isoformat() not in ("2026-11-26","2026-11-27","2026-12-24","2026-12-25","2027-01-01"):
            dates.append(day)
    return [profile(bars(d,d+timedelta(minutes=343),feed),d) for d in reversed(dates)]


def comparison(days,flags):
    def keep(c):
        ctx=c.get("context_test")
        return ctx is not None and all(ctx[k] for k in flags)
    return [portfolio({k:[c for c in d.get(k,[]) if keep(c)] for k in ("rows","trials")},PATTERNS)
            for d in days]


def priority_report(result):
    out=["","### Matched entry comparisons","",
         "A = top 20 above usual opening volume. R = 15-minute lead over IWM of at least one percentage point. V = rise from open above the mean absolute move at that minute over 14 earlier sessions. Only complete inputs enter any row. Stress adds 2¢ per share.","",
         "| Feed | Rules | Sessions | Closed | Net | Stress | Unknown |","|---|---|---:|---:|---:|---:|---:|"]
    for feed in ("SIP","IEX"):
        days=[d for k,d in result["days"].items() if k.endswith(feed) and "activity_rank" in d]
        if not days:
            continue
        for flags in ("","A","R","V","AR","AV","RV","ARV"):
            ledgers=comparison(days,flags)
            rows=[c for x in ledgers for c in x["closed"]]
            net=sum(round(c["net"]*100) for c in rows)
            stress=net-2*sum(c["qty"] for c in rows)
            unknown=sum(x["counts"].get("unknown",0) for x in ledgers)
            out.append(f"| {feed} | {flags or 'Matched'} | {len(days)} | {len(rows)} | {money(net) if rows else '—'} | {money(stress) if rows else '—'} | {unknown} |")
    return out


def usable_at(data,start,end):
    names=[]
    for name in NAMES:
        if end not in data[name]:
            continue
        rows=[bar for stamp,bar in sorted(data[name].items()) if stamp<=end]
        if r.completed_session_bars({"bars":rows},start,end+timedelta(minutes=1))[1]=="usable":
            names.append(name)
    return names


def observe(start, now, feed, history, historical=False, past=None):
    close = start + timedelta(minutes=390)
    cutoff = now - timedelta(minutes=20 if feed=="sip" else 0)
    end = min(close,cutoff.replace(second=0,microsecond=0))-timedelta(minutes=1)
    if end<start:
        return dict(status="waiting",rows=[])
    data = bars(start,end,feed)
    check=coverage(data,start,end,feed) if start.date()==now.date() and all(s in data for s in NAMES) else None
    indexes = {s:data.pop(s) for s in r.PROXIES}
    available = sum(bool(b) for b in data.values())
    current = sum(end in b for b in data.values())
    complete = cutoff>=close
    record = dict(status="closed" if complete else "partial",through=end.isoformat(),
                  available=available,current=current,rows=[])
    if check is not None:
        record["coverage_check"]=check
        shared=min(close,(now-timedelta(minutes=20)).replace(second=0,microsecond=0))-timedelta(minutes=1)
        if start<=shared<=end:
            record["shared_cutoff"]=shared.isoformat()
            record["shared_usable"]=usable_at(data,start,shared)
    if not available or not all(indexes.values()):
        if past is not None:
            past.clear()
        record["status"]="missing_data"
        return record
    record["opening_volume"]=opening_volume(data,start)
    updates = []
    record["trials"]=[]
    record["counts"]=r.Counter()
    by_time=r.opportunities(start,data,record["counts"],not historical)
    independent(start,data,by_time,record["counts"])
    retests(start,data,by_time,record["counts"])
    for stamp,batch in sorted(by_time.items()):
        if stamp+timedelta(seconds=2)>cutoff:
            continue
        for c in batch:
            c["market"] = r.decision_context(stamp-timedelta(minutes=1),c["symbol"],data,indexes)
            if "patterns" in c and not combined_market(c["market"]):
                c.update(signal="market_filter" if c["market"] else "missing_market",outcome="unscored")
                record["trials"].append(c)
                continue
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
            if c["signal"]=="qualified":
                time_exits(c,data[c["symbol"]],stamp)
            if "trial" not in c and "gross_r" in c and c["market"]:
                updates.append((group,(1+c["gross_r"])*(c["entry"]-c["stop"])/(c["target"]-c["stop"])))
    if past is not None:
        current=profile(data,start)
        if end>=start+timedelta(minutes=4):
            annotate(record,current,past)
        if complete:
            past[:]=past[-13:]+[current]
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
    prior=None
    dates=[(2026,12,d) for d in CHECK] if check else WINDOW
    for year,month,number in dates:
        start=datetime(year,month,number,9,30,tzinfo=r.NY)
        day=number if check else start.date().isoformat()
        if start.date()>now.date():
            continue
        if not check and start.date()==now.date():
            days[f"{day} IEX"]=observe(start,now,"iex",history,past=warm(start,"iex") if now>=start+timedelta(minutes=23) else None)
        if prior is None and now>=start+timedelta(minutes=43):
            prior=warm(start,"sip")
        days[f"{day} SIP"]=observe(start,now,"sip",history,past=prior)
    return dict(mode="PAPER_DRY_RUN",orders_submitted=0,as_of=now.isoformat(),
                window="December cross-check" if check else "December–January forward test",
                days=days,history=history)


def extended(now):
    """Fixed research list. Evaluate all 220 prior dates without training on later outcomes."""
    if os.getenv("INTRADAY_PAPER_ORDERS")!="0":
        raise ValueError("Dry run only")
    days={}
    prior=[]
    history=[[0,0.],[0,0.]]
    for month,end,holiday in ((1,31,19),(2,28,16),(3,27,0),(4,29,3),(5,31,25),
                              (6,29,19),(7,29,3),(8,28,0),(9,29,7),(10,30,0),(11,30,26)):
        for number in range(1,end+1):
            start=datetime(2026,month,number,9,30,tzinfo=r.NY)
            if start.weekday()>=5 or number==holiday or (month,number) in ((1,1),(11,27)):
                continue
            days[start.date().isoformat()+" SIP"]=observe(start,now,"sip",history,True,prior)
    return dict(mode="PAPER_DRY_RUN",orders_submitted=0,as_of=now.isoformat(),
                window="Historical pattern comparison",days=days,history=history)


def portfolio(day, include=(), *, unresolved=None):
    """Single-day simulation. Reserve before observing fills, release after exit minute."""
    from intraday_engine import MAX_POSITIONS, RISK
    pool = day["rows"] + [c for c in day.get("trials",[]) if c.get("trial") in include]
    active, closed, rejected = {}, [], r.Counter()
    unpriced = r.Counter()
    peak = peak_slots = losses = 0
    def release(when):
        nonlocal losses
        for symbol,(until, _, _, c) in list(active.items()):
            if until is not None and until < when:
                del active[symbol]
                if "net" in c:
                    closed.append(c)
                    # Profits cannot replenish today's budget. Reserve two extra cents.
                    losses += max(0, 2*c["qty"]-round(100*c["net"]))

    candidates = [c for c in pool if c["signal"]=="qualified"]
    for c in sorted(candidates,key=lambda x:(x["decision"],"trial" in x,x["symbol"])):
        stamp = datetime.fromisoformat(c["decision"])
        release(stamp)
        symbol, qty = c["symbol"], c["qty"]
        value = round(100*c["entry"])*qty
        risk = (round(100*c["entry"])-round(100*c["stop"])+
                ceil(c["cost"]*100-1e-9)+2)*qty
        committed = sum(a[1] for a in active.values())
        reserved = sum(a[2] for a in active.values())
        if symbol in active:
            rejected["duplicate"] += 1
        elif (not isinstance(qty,int) or qty<=0 or not 0<c["stop"]<c["entry"]<c["target"]
              or c["cost"]<.02 or risk>100*RISK or value>100*r.MAX_EXPOSURE/MAX_POSITIONS):
            rejected["size"] += 1
        elif len(active)>=MAX_POSITIONS or committed+value>100*r.MAX_EXPOSURE:
            rejected["capacity"] += 1
        elif losses+reserved+risk>100*r.DAILY_LOSS:
            rejected["loss_budget"] += 1
        else:
            until = None
            if "net" in c:
                until = datetime.fromisoformat(c["exit_minute"])
                if until < stamp or until.date()!=stamp.date():
                    raise ValueError("Invalid simulated exit")
            elif c["outcome"] in ("ask_outside_limit","open_outside_limit"):
                until = stamp
                rejected["no_fill"] += 1
            else:
                rejected["unknown"] += 1
                unpriced[c['outcome']] += 1
                if unresolved is not None:
                    unresolved.append(c)
            active[symbol] = (until,value,risk,c)
            peak = max(peak,committed+value)
            peak_slots = max(peak_slots,len(active))
    release(datetime.max.replace(tzinfo=r.NY))
    return dict(closed=closed,counts=dict(rejected),unpriced=dict(unpriced),peak=peak,slots=peak_slots)


def supported(history):
    """Experimental evidence screen. Only previous closed sessions may enter history."""
    if len(history)<20:
        return False
    names, dates = r.Counter(), r.Counter()
    for c in history:
        profit = round(c["net"]*100) - 2*c["qty"]
        names[c["symbol"]] += profit
        dates[c["decision"][:10]] += profit
    values = [dates[d] for d in sorted(dates)]
    mid = len(values)//2
    return (sum(values[:mid])>0 and sum(values[mid:])>0
            and sum(values)>max(max(names.values()),max(values)))


def prior_only(days):
    """Rebuild each alternative independently. Today's results cannot select today's tags."""
    history = {p:[] for p in ALTERNATIVES}
    ledgers = []
    for day in sorted(days,key=lambda d:d["through"]):
        labels = tuple(p for p in ALTERNATIVES if supported(history[p]))
        ledger = portfolio(day,labels)
        ledger["included"] = labels
        ledgers.append(ledger)
        for p in ALTERNATIVES:
            history[p].extend(c for c in portfolio(day,(p,))["closed"] if c.get("trial")==p)
    return ledgers


def turnover(result):
    out = ["","### Turnover with shared capital","",
           "Fixed daily capital of $5,000. At most five simultaneous reservations of up to $400 each, $25 planned risk each and $100 daily loss budget, including 2¢ extra cost per share. Gaps can exceed planned loss. No daily trade quota. Baseline wins same-minute ties, then alphabetical order. Unknown outcomes reserve capacity through the close.",
           "", "Each row adds the indicated unique candidates to the baseline. Pattern overlaps use the first matching label. Only closed sessions count, including days with zero signals. Costs are stressed on the same completed simulations.",
           "", "Prior only starts afresh in this window. It adds a pattern only after 20 completed simulations on earlier days with gains after 2¢ stress in both chronological halves of active days and after removing the strongest day or symbol separately. This exploratory screen cannot enable trading.",
           "", "| Feed | Added | Days | Closed | Per day | Most in a day | Net | +1¢ | +2¢ | Unknown |",
           "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for feed in ("IEX","SIP"):
        days=[d for k,d in result["days"].items() if k.endswith(feed) and d["status"]=="closed"]
        if not days:
            continue
        for labels in [(),*((p,) for p in ALTERNATIVES),FIRST,PATTERNS,None]:
            ledgers=prior_only(days) if labels is None else [portfolio(d,labels) for d in days]
            closed=[c for ledger in ledgers for c in ledger["closed"]]
            n=len(closed)
            high=max(len(x["closed"]) for x in ledgers)
            unknown=sum(x["counts"].get("unknown",0) for x in ledgers)
            label="first three" if labels==FIRST else "all five" if labels==PATTERNS else (labels[0] if labels else "none")
            if labels is None:
                label="prior only"
            nets=" | ".join(money(sum(round(c["net"]*100)-i*c["qty"] for c in closed)) if n else "—"
                            for i in range(3))
            out.append(f"| {feed} | {label} | {len(days)} | {n} | {n/len(days):.2f} | {high} | {nets} | {unknown} |")
    return out


def opening_volume(data,start):
    stamps=[start+timedelta(minutes=i) for i in range(5)]
    return {s:sum(rows[t]["v"] for t in stamps) for s,rows in data.items()
            if all(t in rows and rows[t]["v"]>0 for t in stamps)}


def in_play(days):
    """Rank only after five completed minutes, using 14 earlier observed sessions."""
    for i,d in enumerate(days):
        if i<14:
            continue
        ratios={}
        for symbol,v in d.get("opening_volume",{}).items():
            prior=[x.get("opening_volume",{}).get(symbol) for x in days[i-14:i]]
            if all(prior) and v*14>sum(prior):
                ratios[symbol]=14*v/sum(prior)
        names=sorted(ratios,key=lambda s:(-ratios[s],s))[:20]
        def eligible(c):
            return c["symbol"] in names and datetime.fromisoformat(c["decision"]).time()>=time(9,35)
        yield portfolio({k:[c for c in d.get(k,[]) if eligible(c)] for k in ("rows","trials")},PATTERNS)


def screens(c):
    """Exploratory hypotheses using only values known before the fill check."""
    m=c["market"]
    risk=c["entry"]-c["stop"]
    return {
        "Low friction": c["cost"]<=.10*risk+1e-9,
        "Broad strength": m["advancing"]==4 and m["breadth"]>=.65,
        "Relative leader": m["relative"]>=.01,
        "Ask inside": c["ask"]<=c["original_limit"],
        "Payoff cushion": c["target"]-c["entry"]-c["cost"]-.02>=1.5*(risk+c["cost"]+.02)-1e-9,
    }


def screened(day,label):
    def keep(c):
        return c["signal"]=="qualified" and screens(c)[label]
    return portfolio({k:[c for c in day.get(k,[]) if keep(c)] for k in ("rows","trials")},PATTERNS)


def screen_report(result):
    out=["","### Experimental entry screens","",
         "Each filter applies separately to the baseline and five patterns together. All account limits remain in force. Net excludes unknown outcomes. Stress adds 2¢ per share. Opening volume uses the top 20 above their own five-minute average over 14 prior study sessions after warm-up. No screen changes execution or learning.","",
         "| Feed | Screen | Closed | Net | Stress | Unknown |","|---|---|---:|---:|---:|---:|"]
    for feed in ("SIP","IEX"):
        days=[d for k,d in result["days"].items() if k.endswith(feed) and d["status"]=="closed"]
        if not days:
            continue
        for label in ("Low friction","Broad strength","Relative leader","Ask inside","Payoff cushion","Opening volume"):
            if label=="Opening volume" and (len(days)<=14 or not all("opening_volume" in d for d in days)):
                continue
            ledgers=(list(in_play(sorted(days,key=lambda d:d["through"]))) if label=="Opening volume"
                     else [screened(d,label) for d in days])
            rows=[c for l in ledgers for c in l["closed"]]
            unknown=sum(l["counts"].get("unknown",0) for l in ledgers)
            net=sum(round(c["net"]*100) for c in rows)
            stress=net-2*sum(c["qty"] for c in rows)
            out.append(f"| {feed} | {label} | {len(rows)} | {money(net) if rows else '—'} | {money(stress) if rows else '—'} | {unknown} |")
    return out


def recovering(c):
    """Exploratory recovery below the open. No effect on eligibility or position sizing."""
    ctx=c.get("context_test")
    return bool(c.get("signal")=="qualified" and ctx and ctx["R"]
                and ctx["move"]<=0 and ctx["volume_ratio"]>1
                and c.get("trial") in (None,*PATTERNS))


def recovery_report(result):
    out=["","### Recovery watch · research only","",
         "Above-average opening volume, at least one percentage point stronger than IWM over 15 minutes and still at or below the open. Each feed is a separate reconstruction. Snapshots overlap. No execution or training changes.","",
         "| Session | Qualified | Closed | Net | Extra 2¢ | Unresolved |","|---|---:|---:|---:|---:|---:|"]
    for key,d in result["days"].items():
        if "activity_rank" not in d:
            continue
        pool=[c for c in d["rows"]+d.get("trials",[]) if recovering(c)]
        ledger=portfolio(dict(rows=pool))
        rows=ledger["closed"]
        net=sum(round(c["net"]*100) for c in rows)
        stress=net-2*sum(c["qty"] for c in rows)
        out.append(f"| {key} | {len(pool)} | {len(rows)} | {money(net) if rows else '—'} | {money(stress) if rows else '—'} | {ledger['counts'].get('unknown',0)} |")
    return out


def recovery_learning(days):
    """Compare fixed exits chronologically. Rebuild from closed SIP days only."""
    histories={cap:[] for cap in (0,10,20)}
    unknown={cap:0 for cap in histories}
    selected=[]
    choices={}
    def report(cap):
        rows=histories[cap]
        dates,names=r.Counter(),r.Counter()
        net=0
        for c in rows:
            net+=round(100*c["net"])
            stressed=round(100*c["net"])-2*c["qty"]
            names[c["symbol"]]+=stressed
            dates[c["decision"][:10]]+=stressed
        stress=sum(dates.values())
        floor=stress-max(0,max(names.values(),default=0),max(dates.values(),default=0))
        return dict(n=len(rows),net=net,stress=stress,floor=floor,
                    unknown=unknown[cap],eligible=supported(rows) and not unknown[cap])
    def choose():
        reports={cap:report(cap) for cap in histories}
        return max((c for c in histories if reports[c]["eligible"]),
                   key=lambda c:reports[c]["floor"],default=None)
    sessions=sorted((d for k,d in days.items() if k.endswith(" SIP")
                     and d["status"]=="closed" and "activity_rank" in d),key=lambda d:d["through"])
    for d in sessions:
        date=d["through"][:10]
        if date in choices:
            raise ValueError("Duplicate session")
        chosen=choose()
        choices[date]=chosen
        pool=[c for c in d["rows"]+d.get("trials",[]) if recovering(c)]
        for cap in histories:
            ledger=portfolio(dict(rows=[dict(c,**c.get(f"cap_{cap}",{})) for c in pool]))
            histories[cap].extend(ledger["closed"])
            unknown[cap]+=ledger["counts"].get("unknown",0)
            if chosen==cap:
                selected.extend(ledger["closed"])
    return dict(choices=choices,next_exit=choose(),arms={str(c):report(c) for c in histories},
                selected=len(selected),selected_net=sum(round(100*c["net"]) for c in selected))


def learning_report(result):
    study=result.get("recovery_learning") or recovery_learning(result["days"])
    out=["","### Recovery exit comparison","",
         "Each closed SIP session counts once. Partial sessions and IEX snapshots do not train the comparison. A simulated exit rule must pass the prior-session evidence screen with zero unresolved cases. No orders or automatic deployment.",
         "", "| Exit | Closed | Net | Stress | Worst after removing best day or symbol under stress | Unknown |",
         "|---|---:|---:|---:|---:|---:|"]
    for cap,v in study["arms"].items():
        label="Standard" if cap=="0" else cap+" min"
        cells=" | ".join(money(v[k]) if v["n"] else "—" for k in ("net","stress","floor"))
        out.append(f"| {label} | {v['n']} | {cells} | {v['unknown']} |")
    next_cap=study["next_exit"]
    next_label={None:"abstain",0:"standard",10:"10 minutes",20:"20 minutes"}[next_cap]
    out.extend(["",f"Completed sessions {len(study['choices'])}. Prior-selected simulations {study['selected']}. Next research choice — {next_label}."])
    return out


def cost_comparison(days):
    """Separate simulated books, using pre-decision quotes only for selection."""
    rules={"All recoveries":lambda c:True,
           "One-cent spread":lambda c:round(c["ask"]-c["bid"],6)<=.01,
           "No limit increase":lambda c:c["entry"]<=c["original_limit"],
           "Cost within 15% of risk":lambda c:c["cost"]<=.15*(c["entry"]-c["stop"])+1e-9}
    sessions={}
    for key,d in days.items():
        if key.endswith(" SIP") and d["status"]=="closed" and "activity_rank" in d:
            date=d["through"][:10]
            if date in sessions:
                raise ValueError("Duplicate session")
            sessions[date]=[c for c in d["rows"]+d.get("trials",[]) if recovering(c)]
    report={}
    for name,rule in rules.items():
        rows=[]
        unknown=0
        for date in sorted(sessions):
            ledger=portfolio(dict(rows=[c for c in sessions[date] if rule(c)]))
            rows.extend(ledger["closed"])
            unknown+=ledger["counts"].get("unknown",0)
        by_day,by_symbol=r.Counter(),r.Counter()
        for c in rows:
            pnl=round(c["net"]*100)-2*c["qty"]
            by_day[c["decision"][:10]]+=pnl
            by_symbol[c["symbol"]]+=pnl
        net=sum(round(c["net"]*100) for c in rows)
        stress=sum(by_day.values())
        report[name]=dict(closed=len(rows),unknown=unknown,net=net,stress=stress,
                          shares=sum(c["qty"] for c in rows),
                          floor=stress-max(0,max(by_day.values(),default=0),max(by_symbol.values(),default=0)))
    return report


def cost_report(result):
    rows=result.get("cost_comparison") or cost_comparison(result["days"])
    out=["","### Recovery entry costs · closed SIP sessions only","",
         "Independent simulations with standard exits. Stress adds 2¢ per share. Floor removes the best day or symbol from stressed results, whichever hurts more. These comparisons cannot select trades.","",
         "| Screen | Closed | Unknown | Net | Stress | Floor |","|---|---:|---:|---:|---:|---:|"]
    for label,v in rows.items():
        values=" | ".join(money(v[k]) if v["closed"] else "—" for k in ("net","stress","floor"))
        out.append(f"| {label} | {v['closed']} | {v['unknown']} | {values} |")
    return out


def dashboard(result):
    out=["## Bot 2 · "+result["window"],"",result["as_of"],
         "", "Read-only simulations using the December 16 research list. IEX uses completed bars available at scan time. SIP trails by 20 minutes. The feeds overlap and should never be added together.",
         "", "Fresh counts symbols with a bar at the cutoff. Net covers completed qualified outcomes only. A dash means none. Adaptive is a separate comparison using prior closed SIP days rebuilt on each run.",
         "", "| Session | State | Fresh | Qualified | Closed | Net | Adaptive signals |",
         "|---|---|---:|---:|---:|---:|---:|"]
    for key,d in result["days"].items():
        q=[c for c in d["rows"] if c["signal"]=="qualified"]
        closed=[c for c in q if "net" in c]
        net=money(sum(round(c["net"]*100) for c in closed)) if closed else "—"
        out.append(f"| {key} | {d['status']} | {d.get('current',0)}/{len(NAMES)} | {len(q)} | {len(closed)} | {net} | {sum(bool(c.get('adaptive')) for c in d['rows'])} |")
    out += ["","### Entry checks","","Counts show how many setups survived each successive check. SIP and IEX are separate. Days are rebuilt from the open on every scan.","",
            "| Session | Pattern | Pressure | Bars | Risk | Breakout | Confirmed | Scored or skipped |",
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
        for label in ("coverage","breakout","both","second_minute")+ALTERNATIVES:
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
    out += coverage_report(result)
    for key,iex in result["days"].items():
        if not key.endswith(" IEX") or "shared_cutoff" not in iex:
            continue
        sip=result["days"].get(key.replace(" IEX"," SIP"),{})
        if sip.get("shared_cutoff")==iex["shared_cutoff"]:
            a,b=set(iex["shared_usable"]),set(sip["shared_usable"])
            out.extend(["",f"At {iex['shared_cutoff']}, {len(a & b)} symbols had usable bars on both feeds, {len(a-b)} only on IEX and {len(b-a)} only on delayed SIP. No signals use mixed feeds."])
    if result.get("window") == "December–January forward test":
        from bot2_spread_study import forward_summary
        out += forward_summary(result)
    out += recovery_report(result) + learning_report(result) + cost_report(result)
    out += turnover(result) + screen_report(result) + priority_report(result)
    return "\n".join(out)


if __name__=="__main__":
    result=extended(datetime.now(r.NY)) if os.getenv("EXTENDED")=="true" else run(datetime.now(r.NY),os.getenv("CROSS_CHECK")=="true")
    result["cost_comparison"]=cost_comparison(result["days"])
    result["recovery_learning"]=recovery_learning(result["days"])
    path=Path("docs/data/bot2_forward.json")
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,sort_keys=True))
    print(dashboard(result))
    if not result["days"] or any(d["status"]=="missing_data" for d in result["days"].values()):
        raise ValueError("Incomplete observation window")
