"""Render an offline, aggregate-only GitHub dashboard from the learning replay."""
import json
import random
import sys
from collections import Counter
from pathlib import Path


def cents(row):
    return round(row.get("net", 0)*100)


def money(x):
    return ("−" if x < 0 else "") + f"${abs(x)/100:.2f}"


def metrics(days, trial=False):
    curve = peak = drawdown = 0
    values = []
    for _, day in days:
        batch = [c.get("penny_trial", c) if trial else c for c in day["candidates"]]
        realized = [cents(c) for c in batch if "net" in c]
        values.extend(realized)
        curve += sum(realized)
        peak = max(peak, curve)
        drawdown = max(drawdown, peak-curve)
    gains = sum(max(v, 0) for v in values)
    losses = gains - curve
    return dict(count=len(values), net=curve, drawdown=drawdown,
                average=money(curve/len(values)) if values else "—",
                win=f"{sum(v>0 for v in values)/len(values):.1%}" if values else "—",
                factor=f"{gains/losses:.2f}" if losses else "—")


def concentration(days, trial=False):
    active = [metrics([d], trial) for d in days]
    results = [m["net"] for m in active if m["count"]]
    return (len(results), sum(x > 0 for x in results),
            money(sum(results)-max(results)) if len(results)>1 else "—")


def validation(days):
    base, trial = [metrics(days, arm) for arm in (False, True)]
    out = ["", "### Risk and consistency", "", "| Metric | Base | Trial |", "|---|---:|---:|"]
    for title,key in [("Win rate","win"),("Net per outcome","average"),("Profit factor","factor")]:
        out.append(f"| {title} | {base[key]} | {trial[key]} |")
    out += [f"| Max decline | {money(base['drawdown'])} | {money(trial['drawdown'])} |",
            "", "Max decline measures the largest drop from a prior peak in cumulative daily simulated results. Profit factor divides net gains on winners by absolute losses on losers.",
            "", "### Chronological checks", "", "Each block uses up to 55 recorded sessions. Counts include completed simulations only. These dates have already informed research.",
            "", "| Through | Base · n | Trial · n |", "|---|---:|---:|"]
    for i in range(0,len(days),55):
        block = days[i:i+55]
        cells = [f"{money(m['net'])} · {m['count']}" for m in (metrics(block),metrics(block,True))]
        out.append(f"| {block[-1][0]} | {' | '.join(cells)} |")
    out += ["", "<details><summary>Inspect the opportunities affected by the one-cent rule</summary>", "",
            "These groups use the original outcome. The trial can change both the number of entries and the sizes of positions.", "",
            "| Original status | Cases | Trial outcomes | Trial net |", "|---|---:|---:|---:|"]
    changed = [c for _, day in days for c in day["candidates"] if "penny_trial" in c]
    for label, group in [("Above limit",[c for c in changed if c["outcome"]=="ask_outside_limit"]),
                         ("Completed",[c for c in changed if "net" in c]),
                         ("Other",[c for c in changed if "net" not in c and c["outcome"]!="ask_outside_limit"])]:
        v = [cents(c["penny_trial"]) for c in group if "net" in c["penny_trial"]]
        out.append(f"| {label} | {len(group)} | {len(v)} | {money(sum(v))} |")
    out += ["", "</details>", "", "### Dependence on the best day", "",
            "Days with completed outcomes only. The last column removes the highest net day in each row independently.", "",
            "| Window | Green days | Net ex-best |", "|---|---:|---:|"]
    for label, window in [("Full", days), ("Last 55", days[-55:])]:
        if label != "Full" and len(days) <= 55:
            continue
        for arm in (False, True):
            active, green, remaining = concentration(window, arm)
            name = "trial" if arm else "base"
            out.append(f"| {label} {name} | {green}/{active} | {remaining} |")
    return out + [""]


def prior_scores(days, trial):
    """Replay each arm separately, including skipped outcomes only after close."""
    history = {}
    for date, day in days:
        updates = []
        for c in day["candidates"]:
            v = c.get("penny_trial", c) if trial else c
            if "group" not in v:
                continue
            _, cheap, higher = v["group"]
            key = cheap, higher
            n, total = history.get(key, (0, 0))
            # Zero-centered prior equivalent to 20 observations.
            score = total/(20+n)
            yield date, c, v, n, score
            if "net" in v:
                risk = (v["entry"]-c["stop"])*v["qty"]
                if risk <= 0:
                    raise ValueError("Invalid planned risk")
                updates.append((key, v["net"]/risk))
        for key, r in updates:
            n, total = history.get(key, (0, 0))
            history[key] = n+1, total+r


def combined_market(m):
    return bool(m and m["advancing"]>=3 and m["returns"]["IWM"]>0 and
                m["breadth"]>=.5 and m["relative"]>0 and m["volatility"]<=.003)


def entry_checks(c, v):
    m = c.get("market")
    rising = bool(m and m["advancing"] >= 3)
    low = v["cost"] <= .2*(v["entry"]-c["stop"])+1e-10
    return {"All":True, "Low cost":low, "Rising":rising,
            "Combined":combined_market(m), "Rising + low cost":rising and low,
            "Combined + low cost":combined_market(m) and low}


def guard_audit(days, trial):
    from datetime import datetime
    results = {}
    history = {}
    for i, (_, day) in enumerate(days):
        updates = []
        for c in day["candidates"]:
            v = c.get("penny_trial", c) if trial else c
            if "cost" not in v:
                continue
            checks = entry_checks(c,v)
            key = (checks["Rising"], checks["Low cost"])
            past = history.get(key, [])
            checks["Rolling"] = bool(c.get("market") and len(past)>=20 and sum(past[-20:])>0)
            if "net" not in v:
                continue
            elapsed = datetime.fromisoformat(v["exit_minute"])-datetime.fromisoformat(c["decision"])
            early = v["outcome"]=="stop" and 0<=elapsed.total_seconds()<300
            net = cents(v)
            stress = net-v["qty"]
            for name, keep in checks.items():
                r = results.setdefault(name,dict(kept=0, avoided=0, missed=0, forgone=0,
                                                blocks=[0]*((len(days)+54)//55), stress=0, fees=0, shares=0))
                if keep:
                    r["kept"] += 1
                    r["blocks"][i//55] += net
                    r["stress"] += stress
                    r["fees"] += v["cost"]*v["qty"]*100
                    r["shares"] += v["qty"]
                else:
                    r["avoided"] += int(early)
                    r["missed"] += int(net>0)
                    r["forgone"] += max(0,net)
            if c.get("market"):
                updates.append((key,stress))
        for key,value in updates:
            history.setdefault(key,[]).append(value)
    return results


def guard_table(days):
    out = ["", "### What would screening out early stops cost?", "",
           "Each filter uses information available at entry. Skipped winners and early stops are counted afterward. Market filters skip missing context. Low cost means modeled costs at most 20% of planned risk.",
           "", "Rolling requires positive net after an extra cent per share across the last 20 completed simulations from earlier days in the same rising-market and low-cost categories. It skips groups without 20 examples. This is a retrospective test."]
    for trial in (False,True):
        rows = guard_audit(days,trial)
        out += ["","#### One-cent trial" if trial else "#### Original limits","",
                "| Filter | Kept | Early stops avoided | Wins missed · value |","|---|---:|---:|---:|"]
        for label,r in rows.items():
            out.append(f"| {label} | {r['kept']} | {r['avoided']} | {r['missed']} · {money(r['forgone'])} |")
        out += ["","| Filter | Net | Stress | Positive blocks |","|---|---:|---:|---:|"]
        for label,r in rows.items():
            b = r["blocks"]
            out.append(f"| {label} | {money(sum(b))} | {money(r['stress'])} | {sum(x>0 for x in b)}/{len(b)} |")
        out += ["", "Approximate gross adds modeled costs back to rounded net results. Break-even is the maximum average round-trip cost per share at unchanged fills. Actual execution costs remain unverified.",
                "", "| Filter | Gross | Costs | Break-even |","|---|---:|---:|---:|"]
        for label,r in rows.items():
            if r["shares"]:
                gross = sum(r["blocks"])+r["fees"]
                limit = f"{gross/r['shares']:.2f}¢" if gross >= 0 else "Loss before costs"
                out.append(f"| {label} | {money(gross)} | {money(r['fees'])} | {limit} |")
    return out+[""]


def payoff_blocks(days, trial):
    """Estimate average exit location using only prior completed sessions."""
    history = {True: [0, 0.0], False: [0, 0.0]}
    blocks = []
    for i, (_, day) in enumerate(days):
        if i % 55 == 0:
            blocks.append({k: [] for k in ("Payoff", "Combined payoff", "Adaptive")})
        pending = []
        for c in day["candidates"]:
            v = c.get("penny_trial", c) if trial else c
            if "cost" not in v:
                continue
            risk = v["entry"] - c["stop"]
            reward = c["target"] - v["entry"]
            if min(risk, reward) <= 0:
                raise ValueError("Invalid stop or target")
            span = risk + reward
            cost = v["cost"] + .01
            group = combined_market(c.get("market"))
            count, total = history[group]
            enough = reward-cost >= risk+cost-1e-10
            # Shrink toward the current candidate's break-even exit location.
            hurdle = (risk+cost)/span
            expected = span * (total-count*hurdle)/(count+20)
            passed = {"Payoff":enough, "Combined payoff":enough and group,
                      "Adaptive":bool(c.get("market")) and enough and count>=20 and expected>1e-10}
            if "net" not in v:
                continue
            for label, keep in passed.items():
                if keep:
                    blocks[-1][label].append((cents(v),v["qty"],i,c["symbol"]))
            if c.get("market"):
                pending.append((group,(v["gross_r"]+1)*risk/span))
        for group, location in pending:
            history[group][0] += 1
            history[group][1] += location
    return blocks


def payoff_review(days):
    out = ["", "### Can the target cover the risk?", "",
           "Payoff requires a planned gain at least as large as the planned loss after modeled costs plus 1¢ per share on either outcome. Combined payoff also requires the combined market filter.",
           "", "Adaptive uses the payoff test and at least 20 prior outcomes in the same market group (combined filter passed or failed). It requires the historical average exit location between stop and target to exceed the current break-even point. Missing market data is excluded from adaptive scoring.",
           "", "Each block shows ordinary net and completed outcomes. A dash means no completed outcomes. Stress adds 1¢ per share. These are retrospective tests on previously studied dates."]
    for trial in (False,True):
        blocks = payoff_blocks(days, trial)
        out += ["","#### One-cent trial" if trial else "#### Original limits","",
                "| Through | Payoff | Combined payoff | Adaptive |","|---|---:|---:|"]
        def cells(block, stress=False):
            return " | ".join(f"{money(sum(n-q*stress for n,q,_,_ in vals))} · {len(vals)}" if vals else "—"
                              for vals in block.values())
        for i,b in enumerate(blocks):
            out.append(f"| {days[min(len(days),(i+1)*55)-1][0]} | {cells(b)} |")
        totals = {k:[pair for b in blocks for pair in b[k]] for k in blocks[0]}
        out.extend([f"| Full | {cells(totals)} |",f"| Stress | {cells(totals,True)} |"])
        for label, index in [("Ex-best day",2),("Ex-best symbol",3)]:
            groups = []
            for vals in totals.values():
                net = Counter()
                for row in vals:
                    net[row[index]] += row[0]
                groups.append(money(sum(net.values())-max(net.values())) if len(net)>1 else "—")
            out.append(f"| {label} | " + " | ".join(groups) + " |")
    out += ["", "The final two rows remove the strongest day or symbol independently at ordinary costs, keeping the original decisions fixed. A dash there means fewer than two days or symbols."]
    return out+[""]


def timing_review(days):
    from datetime import datetime
    out = ["", "### Early exits and historical scoring", "",
           "Early stops occurred in the entry minute or the following four minutes. They are measured after entry and never used to select candidates. Other outcomes include later stops.",
           "", "The adaptive rule requires at least 20 earlier completed outcomes and positive average net per dollar risked in the same market group (combined filter passed or failed). Updates occur after each session. Missing market data is excluded from this rule.", "",
           "| Version | Early stops · net | Other outcomes · net |", "|---|---:|---:|"]
    checks = []
    for trial, name in [(False,"Base"),(True,"Trial")]:
        history = {True:[],False:[]}
        selected = []
        early, other = [], []
        for date,day in days:
            pending = []
            for c in day["candidates"]:
                v = c.get("penny_trial",c) if trial else c
                if "net" not in v:
                    continue
                elapsed = datetime.fromisoformat(v["exit_minute"])-datetime.fromisoformat(c["decision"])
                if elapsed.total_seconds()<0:
                    raise ValueError("Exit precedes decision")
                bucket = early if v["outcome"]=="stop" and elapsed.total_seconds()<300 else other
                bucket.append(cents(v))
                if not c.get("market"):
                    continue
                key = combined_market(c["market"])
                past = history[key]
                if len(past)>=20 and sum(past)>0:
                    selected.append(v)
                pending.append((key,v["net"]/((v["entry"]-c["stop"])*v["qty"])))
            for key,r in pending:
                history[key].append(r)
        out.append(f"| {name} | {len(early)} · {money(sum(early))} | {len(other)} · {money(sum(other))} |")
        net = sum(map(cents,selected))
        checks.append(f"| {name} | {len(selected)} | {money(net)} | {money(net-sum(v['qty'] for v in selected))} |")
    return out+["","| Adaptive rule | Outcomes | Net | Stress |","|---|---:|---:|---:|"]+checks+[""]


def regime_table(days):
    if not any("market" in c for _,day in days for c in day["candidates"]):
        return []
    rules = {
        "Rising":lambda m:m["advancing"]>=3,
        "Mixed":lambda m:m["advancing"]==2,
        "Falling":lambda m:m["advancing"]<=1,
        "Broad":lambda m:m["breadth"]>=.5,
        "Leader":lambda m:m["relative"]>0,
        "Calm":lambda m:m["volatility"]<=.003,
        "Combined":combined_market,
    }
    out = ["", "### Market conditions before entry", "",
           "Rising means 3–4 of SPY, QQQ, DIA and IWM advanced over 15 minutes. Mixed means two advanced and falling means zero or one. Only completed minutes count.",
           "", "Broad means at least half the other observed stocks advanced. Leaders beat IWM. Calm means SPY realized volatility at or below 0.30%. Combined requires all three, rising markets and a rising IWM.",
           "", "Each row shows simulated net and outcome count, then profitable blocks out of all 55-session blocks, then net with an extra cent per share of costs. Filters overlap. Missing context stays separate."]
    for trial in (False, True):
        out += ["", "#### One-cent trial" if trial else "#### Original entries", "",
                "| Filter | Net · n | Blocks up | Stress |", "|---|---:|---:|---:|"]
        for label in [*rules, "Unknown"]:
            totals = [0]*((len(days)+54)//55)
            count = stress = 0
            for i,(_,day) in enumerate(days):
                for c in day["candidates"]:
                    v = c.get("penny_trial",c) if trial else c
                    ctx = c.get("market")
                    if "net" in v and ((ctx is None) if label=="Unknown" else ctx and rules[label](ctx)):
                        totals[i//55] += cents(v)
                        stress += cents(v)-v["qty"]
                        count += 1
            summary = (f"{money(sum(totals))} · {count} | {sum(x>0 for x in totals)}/{len(totals)} | {money(stress)}"
                       if count else "— | — | —")
            out.append(f"| {label} | {summary} |")
    return out+[""]


def attribution(days):
    if len(days) <= 55:
        return []
    out = ["", "### Which entry conditions held up?", "",
           "Each cell shows net after costs and completed outcomes. Rows overlap. Low cost means modeled round-trip cost at most 20% of planned risk. The recent window covers the last 55 sessions.",
           "", "The prior-only rule requires 20 earlier completed outcomes in the same price and cost group and a positive average net result per dollar risked. It learns separately for each version after each session. All comparisons are exploratory.", ""]
    cutoff = days[-55][0]
    for arm in (False, True):
        rows = list(prior_scores(days, arm))
        out += ["#### One-cent trial" if arm else "#### Original limits", "",
                "| Condition | Earlier | Recent |","|---|---:|---:|"]
        for label, check in [
            ("All", lambda c,v,n,s: True),
            ("Under $20", lambda c,v,n,s: not v["group"][2]),
            ("Low cost", lambda c,v,n,s: v["group"][1]),
            ("Both", lambda c,v,n,s: v["group"][1] and not v["group"][2]),
            ("Other entries", lambda c,v,n,s: not v["group"][1] or v["group"][2]),
            ("Before noon ET", lambda c,v,n,s: c["decision"][11:16] < "12:00"),
            ("Reward ≥ 2× risk", lambda c,v,n,s: v["group"][0]),
            ("Current score positive", lambda c,v,n,s: v["positive"]),
            ("Prior-only rule", lambda c,v,n,s: n>=20 and s>0)]:
            cells = []
            for recent in (False, True):
                values = [cents(v) for d,c,v,n,s in rows if (d>=cutoff)==recent
                          and check(c,v,n,s) and "net" in v]
                cells.append(f"{money(sum(values))} · {len(values)}" if values else "—")
            out.append(f"| {label} | {' | '.join(cells)} |")
        out += ["", "Under $20 with low cost, by period", "",
                "| Through | Wins / outcomes | Net |","|---|---:|---:|"]
        earlier = days[:-55]
        for block in [earlier[i:i+55] for i in range(0,len(earlier),55)]+[days[-55:]]:
            values = [cents(v) for d,c,v,n,s in rows if block[0][0]<=d<=block[-1][0]
                      and v["group"][1] and not v["group"][2] and "net" in v]
            stats = f"{sum(x>0 for x in values)} / {len(values)} | {money(sum(values))}" if values else "— | —"
            out.append(f"| {block[-1][0]} | {stats} |")
        out.append("")
    return out


def report(data):
    if data.get("orders_submitted") != 0 or data.get("version") != 2:
        raise ValueError("Expected a read-only v2 replay")
    days = sorted(data["days"].items())
    rows, changes = [], []
    n = 0
    for date, day in days:
        batch = day["candidates"]
        if day["samples_before"] != n or any(c.get("samples", n) != n for c in batch):
            raise ValueError("History mismatch")
        seen = set()
        for c in batch:
            key = (c["decision"], c["symbol"])
            if key in seen or not key[0].startswith(date+"T"):
                raise ValueError("Duplicate or misdated candidate")
            seen.add(key)
            if "penny_trial" in c:
                t = c["penny_trial"]
                if (t["samples"] != n or t["qty"] <= 0 or
                    t["qty"]*t["entry"] > c["qty"]*c["entry"]+1e-8 or
                    t["qty"]*(t["entry"]-c["stop"]) > c["qty"]*(c["entry"]-c["stop"])+1e-8):
                    raise ValueError("Trial history or risk mismatch")
        count = sum("net" in c for c in batch)
        if day["samples_added"] != count:
            raise ValueError("Outcome count mismatch")
        n += count
        changes.append(sum(cents(c.get("penny_trial", c))-cents(c) for c in batch))
        rows.extend((date, c) for c in batch)
    if not days or data["checkpoint"]["through"] != days[-1][0] or n != len(data["checkpoint"]["history"]):
        raise ValueError("Incomplete checkpoint")
    rng = random.Random(14)
    draws = sorted(sum(rng.choices(changes, k=len(days))) for _ in range(5000))
    out = ["# Bot 2 · Day Trader", "### Historical validation · Research only",
           f"{days[0][0]} through {days[-1][0]} · {len(days)} sessions · {len(rows)} candidates",
           "Simulated outcomes after modeled costs. Candidates are evaluated independently before profitability filtering. Totals do not represent account returns.",
           "| Entry | Outcomes | Wins | Net |\n|---|---:|---:|---:|"]
    def line(label, items, extra=0):
        v = [cents(c)-extra*c["qty"] for c in items if "net" in c]
        out.append(f"| {label} | {len(v)} | {sum(x>0 for x in v)} | {money(sum(v))} |")
    base = [c for _, c in rows]
    alt = [c.get("penny_trial", c) for c in base]
    line("Original", base)
    line("+1¢ eligible", alt)
    out.extend(validation(days))
    out.extend(regime_table(days))
    if any("market" in c for _,c in rows):
        out.extend(payoff_review(days))
        out.extend(timing_review(days))
        out.extend(guard_table(days))
    out.extend(attribution(days))
    out.extend(["", "### Change in net result",
                f"**{money(sum(changes))}** across {sum(x!=0 for x in changes)} sessions with a change. Approximate 95% range from 5,000 paired daily bootstrap samples including inactive days: {money(draws[125])} to {money(draws[4874])}. This assumes independent sessions and holds scores fixed.",
                "", "### Sensitivity checks", "Each cost stress adds 1¢ per share round trip. Positive rows use only favorable prior-history scores.",
                "", "| Scenario | Outcomes | Wins | Net |","|---|---:|---:|---:|"])
    for name, group in [("Base",base),("Trial",alt)]:
        line(name+" stressed",group,1)
        line(name+" positive",[c for c in group if c.get("positive")])
    out.extend(["","### Monthly net after costs","", "| Month | Base | Trial | Trial outcomes |","|---|---:|---:|---:|"])
    for month in sorted({d[:7] for d,_ in days}):
        b = [c for d,c in rows if d.startswith(month)]
        a = [c.get("penny_trial", c) for c in b]
        out.append(f"| {month} | {money(sum(map(cents,b)))} | {money(sum(map(cents,a)))} | {sum('net' in c for c in a)} |")
    out.extend(["","### Coverage","", "| Reason | Base | Trial |","|---|---:|---:|"])
    x,y = [Counter(c["outcome"] for c in group if "net" not in c) for group in (base,alt)]
    for key in sorted(x.keys()|y.keys()):
        out.append(f"| {key.replace('_',' ')} | {x[key]} | {y[key]} |")
    out.extend(["","The trial raises the limit only when the prior ask is exactly 1¢ higher and the bid is at or below the original limit. Share count falls to preserve planned risk and exposure.",
                "", "Missing outcomes contribute zero to totals and are excluded from win counts. Quote checks approximate fills. The current symbol list and repeated use of these dates can bias results. New sessions are needed for independent validation."])
    return "\n".join(out).replace("candidates\nSimulated","candidates\n\nSimulated").replace("returns.\n|","returns.\n\n|")+"\n"


if __name__ == "__main__":
    print(report(json.loads(Path(sys.argv[1]).read_text())))
