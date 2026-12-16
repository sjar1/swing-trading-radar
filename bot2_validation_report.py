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
