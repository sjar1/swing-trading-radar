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
        count = sum("net" in c for c in batch)
        if day["samples_added"] != count:
            raise ValueError("Outcome count mismatch")
        n += count
        changes.append(sum(cents(c.get("penny_trial", c))-cents(c) for c in batch))
        rows.extend((date, c) for c in batch)
    if not days or n != len(data["checkpoint"]["history"]):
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
