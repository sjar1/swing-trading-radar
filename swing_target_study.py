"""Bot 1 read-only comparison of hypothetical exits using sampled IEX trades."""
from copy import deepcopy
from datetime import datetime, time
from zoneinfo import ZoneInfo

EASTERN = ZoneInfo("America/New_York")
from math import isfinite

RATIOS = (1.0, 1.25, 1.5, 2.0)


def advance(previous, signals, paper):
    if not signals.get("generated_at") or not signals.get("signals"):
        return previous
    state = deepcopy(previous)
    active = state.setdefault("active", {})
    done = state.setdefault("completed", [])
    stamp = signals["generated_at"]
    now = datetime.fromisoformat(stamp)
    day = stamp[:10]
    early_close = day == "2026-12-24"
    local = now.astimezone(EASTERN).time()
    if early_close and local >= time(13):
        return previous
    if stamp == state.get("as_of"):
        return state
    sessions = state.setdefault("sessions", [])
    if day not in sessions:
        sessions.append(day)
    state["sessions"] = sessions[-6:]
    state["as_of"] = stamp
    rows = {s["ticker"]: s for s in signals["signals"]}
    for ticker, case in list(active.items()):
        s = rows.get(ticker)
        if "entry" not in case and (now - datetime.fromisoformat(case["start"])).total_seconds() > 480:
            state["missed_entries"] = state.get("missed_entries", 0) + 1
            del active[ticker]
            continue
        if case["day"] not in sessions[-5:]:
            state["incomplete"] = state.get("incomplete", 0) + 1
            del active[ticker]
            continue
        if not s or s.get("signal_trade_at", "") <= case["last"]:
            continue
        trade = datetime.fromisoformat(s["signal_trade_at"].replace("Z", "+00:00"))
        if not 0 <= (now - trade).total_seconds() <= 300:
            continue
        price = float(s["price"])
        if not isfinite(price) or price <= 0:
            continue
        case["last"] = s["signal_trade_at"]
        if "entry" not in case:
            # Only the next fresh print within eight minutes can simulate an entry.
            age = (now - datetime.fromisoformat(case["start"])).total_seconds()
            if not (0 < age <= 480 and trade > datetime.fromisoformat(case["start"])
                    and case["stop"] < price <= case["limit"]):
                state["missed_entries"] = state.get("missed_entries", 0) + 1
                del active[ticker]
                continue
            case["entered_at"] = stamp
            case["entry"] = price
            case["outcomes"] = {}
            continue
        case["last_price"] = price
        risk = case["entry"] - case["stop"]
        move = (price - case["entry"]) / risk
        if "1.25" not in case["outcomes"]:
            case["best_sampled_r"] = max(case.get("best_sampled_r", 0), round(move, 4))
            case["worst_sampled_r"] = min(case.get("worst_sampled_r", 0), round(move, 4))
        final = (len(sessions) >= 5 and sessions[-5] == case["day"]
                 and local >= (time(12, 30) if early_close else time(15, 30)))
        for ratio in RATIOS:
            if move >= ratio or move <= -1 or final:
                case.setdefault("exit_times", {}).setdefault(str(ratio), stamp)
                case["outcomes"].setdefault(str(ratio), round(min(move, ratio), 4))
        if len(case["outcomes"]) == len(RATIOS):
            done.append(dict(case, ticker=ticker, end=stamp))
            del active[ticker]
    state["completed"] = done = done[-100:]
    state["mean_gross_r"] = {str(r): round(sum(c["outcomes"][str(r)] for c in done)/len(done), 4)
                             for r in RATIOS} if done else {}
    for order in paper.get("orders_submitted_this_run", []):
        ticker = order["ticker"]
        s = rows.get(ticker, {})
        if (ticker not in active and s.get("entry_standard", {}).get("version") == 2
                and s.get("entry_confirmation") == "confirmed" and 0 < order["stop"] < order["limit"]):
            context = deepcopy(s.get("swing_context") or {})
            if "cost_per_share" in context:
                fraction = context["cost_per_share"] / (order["limit"] - order["stop"])
                context["cost_fraction"] = round(fraction, 5)
                context["tight_quote"] = (context["ask"] <= order["limit"]
                                          and context["spread"] <= .01 and fraction <= .2 + 1e-9)
            active[ticker] = dict(context=context, day=day, start=stamp, last=s["signal_trade_at"],
                                  limit=order["limit"], stop=order["stop"])
    return state
