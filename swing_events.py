"""Bot 1 PAPER entry controls. No broker calls. Refresh dates before 2028."""
from datetime import datetime, timedelta, date
import math
import re
from statistics import median
from zoneinfo import ZoneInfo

CT = ZoneInfo("America/Chicago")
# BLS schedule/2027, BEA news/schedule/next-year, ISM rob-report-calendar
# Checked 2026-12-30. Month/day, US Central cutoffs, not release times.
DATES = {
    "CPI": "0113 0211 0310 0413 0512 0610 0714 0811 0914 1014 1110 1210",
    "PPI": "0114 0212 0312 0414 0513 0611 0715 0810 0910 1015 1112 1215",
    "Payrolls": "0108 0205 0305 0402 0507 0604 0702 0806 0903 1008 1105 1203",
    "JOLTS": "0105 0202 0309 0330 0504 0602 0629 0803 0831 1005 1102 1201",
    "PCE": "0128 0225 0331 0429 0527 0625 0729 0825 0930 1028 1124 1222",
    "GDP": "0128 0429 0729 1028",
    "ISM_manufacturing": "0105 0201 0301 0401 0503 0601 0701 0802 0901 1001 1101 1201",
    "ISM_services": "0107 0203 0303 0405 0505 0603 0706 0804 0903 1005 1103 1203"
}
BENCHMARKS = ("SPY", "QQQ", "IWM")


def calendar(now):
    local = now.astimezone(CT)
    labels = [k for k, days in DATES.items()
              if local.year == 2027 and local.strftime("%m%d") in days.split()]
    minute = 30 if set(labels) - {"GDP", "PPI"} else 0
    return labels, local.replace(hour=9, minute=minute, second=0, microsecond=0) if labels else None


SECTORS = {"Technology":"XLK", "Healthcare":"XLV", "Financial Services":"XLF",
           "Consumer Cyclical":"XLY", "Consumer Defensive":"XLP", "Real Estate":"XLRE",
           "Energy":"XLE", "Basic Materials":"XLB", "Communication Services":"XLC",
           "Utilities":"XLU", "Industrials":"XLI"}


def market_snapshot(snapshots, symbols, prior, now, profiles):
    changes, groups = {}, {}
    for ticker in set(symbols).union(BENCHMARKS, SECTORS.values()):
        try:
            snap = snapshots[ticker]
            trade, prev = snap["latestTrade"], snap["prevDailyBar"]
            ts = datetime.fromisoformat(trade["t"])
            gap = (now.astimezone(CT).date() - datetime.fromisoformat(prev["t"]).astimezone(CT).date()).days
            price, close = float(trade["p"]), float(prev["c"])
            if not (1 <= gap <= 4 and 0 <= (now-ts).total_seconds() <= 300
                    and 0 < price < math.inf and 0 < close < math.inf):
                continue
            changes[ticker] = round(100*(price/close-1), 4)
            industry = profiles.get(ticker, {}).get("industry")
            if industry and "ETF" not in industry and ticker not in BENCHMARKS:
                groups.setdefault(industry, []).append(ticker)
        except (KeyError, TypeError, ValueError, AttributeError, ArithmeticError):
            continue
    indexes = {k: changes.get(k) for k in BENCHMARKS}
    observed = [changes[k] for k in symbols if k in changes and k not in BENCHMARKS]
    breadth = round(100*sum(v > 0 for v in observed)/len(observed), 2) if observed else None
    weak = []
    for group in groups.values():
        if len(group) >= 6:
            for k in group:
                if median(changes[j] for j in group if j != k) <= -1:
                    weak.append(k)
    current = [v for v in indexes.values() if v is not None]
    falling = 0
    try:
        last = prior["market_guard"]
        if 60 <= (now-datetime.fromisoformat(prior["generated_at"])).total_seconds() <= 300:
            falling = sum(v is not None and last["indexes"].get(k) is not None
                          and v <= last["indexes"][k] - .25 for k,v in indexes.items())
    except (TypeError, ValueError, KeyError, AttributeError):
        pass
    coverage = len(observed)/max(1,len(symbols))
    mode = "uncertain"
    if falling >= 2 or sum(v <= -.75 for v in current) >= 2 or (
            coverage >= .5 and breadth is not None and breadth < 35 and sum(v < 0 for v in current) >= 2):
        mode = "deteriorating"
    elif len(current) == 3 and min(current) > 0 and coverage >= .5 and breadth >= 50:
        mode = "healthy"
    return dict(mode=mode, indexes=indexes, breadth=breadth, observed=len(observed),
                fast_declines=falling, weak_industry=sorted(weak),
                sectors={k:changes.get(v) for k,v in SECTORS.items()})


RULES = {
    "halt": r"trading (?:halted|suspended)|trading halt",
    "offering": r"public offering of|registered direct offering|dilutive offering|at.the.market offering",
    "reverse_split": r"reverse (?:stock |share )?split",
    "FDA": r"pdufa|fda.{0,40}(?:decision|reject|clinical hold|complete response)",
    "negative_news": r"files for bankruptcy|cuts (?:its )?(?:guidance|outlook)|going concern|delisting notice",
}


def company_check(ticker, watch, now):
    profile = watch.get("warning_profiles", {}).get(ticker, {})
    day = now.astimezone(CT).date()
    reasons = []
    earnings = profile.get("next_earnings")
    try:
        if day <= date.fromisoformat(earnings) <= day + timedelta(days=8):
            reasons.append("earnings")
    except (TypeError, ValueError):
        earnings = None
    news = watch.get("news", {})
    articles = news.get("items", {}).get(ticker)
    for article in articles or []:
        try:
            age = (now-datetime.fromisoformat(article["created_at"])).total_seconds()
            if 0 <= age <= 72*3600:
                reasons.extend(k for k,pattern in RULES.items()
                               if re.search(pattern, article["headline"], re.I))
        except (ValueError, KeyError, TypeError):
            continue
    return dict(sector=profile.get("sector"), flags=sorted(set(reasons)), earnings=earnings,
                news=news.get("status") if articles is not None else "unknown")


def restriction(guard, ticker, evidence, cutoff, count):
    mode = guard.get("mode", "uncertain")
    if cutoff:
        try:
            points = evidence["entry_observations"]
            if len(points) != 3 or any(datetime.fromisoformat(p[k]) < cutoff
                                       for p in points for k in ("scan","trade")):
                return "event_wait_for_fresh_scans"
        except (TypeError, ValueError, KeyError):
            return "event_wait_for_fresh_scans"
    if mode == "deteriorating":
        return "market_deteriorating"
    if ticker in guard.get("weak_industry", []):
        return "weak_industry"
    sector = evidence.get("company_check", {}).get("sector")
    change = guard.get("sectors", {}).get(sector)
    if change is not None and change <= -1:
        return "weak_sector"
    flags = evidence.get("company_check", {}).get("flags", [])
    if flags:
        return "company_" + flags[0]
    if mode != "healthy" and count:
        return "uncertain_order_limit"
    return None

def reduced_plan(plan, minimum):
    qty = plan["qty"] // 2
    if qty < minimum:
        return None
    return dict(plan, qty=qty, risk=math.ceil(plan["risk"]*qty/plan["qty"]*100)/100)
