"""Compare Bot 2 strategies on completed SIP sessions. Market data GETs only."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from urllib.error import HTTPError
from urllib.parse import urlencode

from intraday_engine import (
    DAILY_LOSS, DATA, MAX_EXPOSURE, NY, scan_symbols,
    api, completed_session_bars, evaluate, plan,
)

STARTING_EQUITY = 5000
MODELED_COST_PER_SHARE_PER_SIDE = 0.01
SESSIONS = ("2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14")


def pullback(prefix, opening_count):
    signal, reason = evaluate(prefix, opening_count=opening_count)
    if reason != "no_setup":
        return signal
    close = [float(bar["c"]) for bar in prefix]
    anchor = sum(close[-21:-1]) / 20
    recent = close[-6:-1]
    stop = min(float(bar["l"]) for bar in prefix[-6:-1])
    price = close[-1]
    if (close[-6] > anchor and min(recent) < close[-6]
            and price > max(recent[-2:]) and price > anchor
            and 0 < price - stop <= price * 0.025):
        return {"price": price, "stop": stop, "strategy": "trend_pullback"}
    return None


def collect(day):
    start = datetime.combine(day, time(9, 30), NY)
    end = datetime.combine(day, time(16), NY)
    query = urlencode(dict(timeframe="1Min", start=start.isoformat(),
                           end=end.isoformat(), limit=500, feed="sip"))
    market, coverage = {}, {}
    for symbol in scan_symbols():
        try:
            payload = api(DATA, f"/v2/stocks/{symbol}/bars?{query}")
        except HTTPError as exc:
            coverage[symbol] = f"http_{exc.code}"
            continue
        bars, status = completed_session_bars(payload, start, end)
        coverage[symbol] = status
        if bars:
            market[symbol] = {datetime.fromisoformat(bar["t"]).astimezone(NY): bar for bar in bars}
    return start, market, coverage


def follow_through(previous, minute, bars):
    if not previous or previous[0] != minute - 1:
        return None
    original = previous[1]
    price = float(bars[-1]["c"])
    if (not original["price"] < price <= 150 or float(bars[-1]["v"]) <= 0
            or float(bars[-1]["l"]) <= original["stop"]
            or price - original["stop"] > .025 * price):
        return None
    return dict(original, price=price)


def above_noise(signal, bars):
    # Reject stops inside one average minute range, without widening risk.
    if len(bars) < 15:
        return False
    atr = sum(max(float(b["h"]), float(a["c"])) - min(float(b["l"]), float(a["c"]))
              for a, b in zip(bars[-15:-1], bars[-14:])) / 14
    return 0 < atr <= signal["price"] - signal["stop"]


def exit_on_bar(opened, low, high, stop, target, timed, flatten):
    # Opening gaps and scheduled exits precede any later intrabar touches.
    if opened <= stop:
        return "stop", opened
    if opened >= target:
        return "target", target
    if timed or flatten:
        return ("time_limit" if timed else "session_flatten"), opened
    if low <= stop:
        return "stop", stop
    if high >= target:
        return "target", target
    return None, None


def breadth_ok(market, stamp):
    # Equal-weight five-minute breadth of the research universe only.
    prior = stamp - timedelta(minutes=5)
    pairs = [(float(rows[prior]["c"]), float(rows[stamp]["c"]))
             for rows in market.values() if prior in rows and stamp in rows]
    return (len(pairs) >= 5 and len(pairs) * 5 >= len(market) * 4
            and sum(b > a for a, b in pairs) * 5 >= len(pairs) * 3)


def strong_break(rows, stamp):
    window = [rows.get(stamp - timedelta(minutes=i)) for i in range(5, -1, -1)]
    if not all(window):
        return False
    previous, last = window[:-1], window[-1]
    volume = sum(float(b["v"]) for b in previous)
    close, high, low = (float(last[k]) for k in ("c", "h", "l"))
    return (volume > 0 and float(last["v"]) >= 1.5 * volume / 5
            and close > max(float(b["h"]) for b in previous)
            and high > low and close >= low + 0.75 * (high - low))


def simulate(start, market, use_pullback, staggered=False,
             max_positions=2, max_entries=5, position_budget=MAX_EXPOSURE, *, cooldown=0, confirm=False, noise=False, cache=None,
             breadth=False, momentum=False, quick=False):
    resume_at = {}
    confirmations = {}
    filtered = Counter()
    positions, pending, entered_at = {}, {}, {}
    signals, rejections, fills, exits = Counter(), Counter(), Counter(), Counter()
    pnl = peak = drawdown = 0.0
    entries = recycled = closed = 0
    hold_minutes = []
    attribution = []
    setup_by_symbol, excursions = {}, {}
    history = {symbol: [] for symbol in market}
    for minute in range(390):
        stamp = start + timedelta(minutes=minute)
        hour = (stamp - timedelta(hours=1)).strftime("%H:00")
        for symbol, bars in market.items():
            bar = bars.get(stamp)
            if bar is None:
                pending.pop(symbol, None)
                continue
            low, high, opened = (float(bar[key]) for key in ("l", "h", "o"))
            if symbol in pending:
                limit, stop, target, qty = pending.pop(symbol)
                if opened <= limit:
                    positions[symbol] = (limit, stop, target, qty)
                    entered_at[symbol] = minute
                    excursions[symbol] = (limit, limit)
                    entries += 1
                    recycled += int(closed > 0)
                    fills[hour] += 1
            if symbol in positions:
                entry, stop, target, qty = positions[symbol]
                age = minute - entered_at[symbol]
                timed_exit = (staggered and age >= 30) or (quick and age >= 5)
                exit_reason, exit_price = exit_on_bar(
                    opened, low, high, stop, target, timed_exit, stamp.time() >= time(15, 30))
                if exit_price is not None:
                    gross = (exit_price - entry) * qty
                    pnl += gross
                    low_seen, high_seen = excursions.pop(symbol)
                    attribution.append({
                        "symbol": symbol, "setup": setup_by_symbol[symbol],
                        "entry_time": (start + timedelta(minutes=entered_at[symbol])).isoformat(),
                        "exit_time": stamp.isoformat(), "exit_reason": exit_reason,
                        "shares": qty, "entry_price": entry, "exit_price": exit_price,
                        "holding_minutes": minute - entered_at[symbol],
                        "gross_pnl": round(gross, 2),
                        "modeled_net_pnl": round(gross - 2 * qty * MODELED_COST_PER_SHARE_PER_SIDE, 2),
                        "adverse_excursion_per_share": round(min(low_seen, exit_price) - entry, 4),
                        "favorable_excursion_per_share": round(max(high_seen, exit_price) - entry, 4),
                    })
                    peak = max(peak, pnl)
                    drawdown = max(drawdown, peak - pnl)
                    hold_minutes.append(minute - entered_at.pop(symbol))
                    closed += 1
                    exits[hour] += 1
                    if exit_reason == "stop":
                        resume_at[symbol] = minute + cooldown
                    del positions[symbol]
                else:
                    low_seen, high_seen = excursions[symbol]
                    excursions[symbol] = min(low_seen, low), max(high_seen, high)
            history[symbol].append(bar)
        if not time(9, 45) <= stamp.time() < time(15, 14):
            continue
        for symbol, bars in market.items():
            if stamp not in bars:
                continue
            key = (symbol, minute, use_pullback)
            if cache is not None and key in cache:
                quality, signal = cache[key]
            else:
                prefix, quality = completed_session_bars(
                    {"bars": history[symbol]}, start, stamp + timedelta(minutes=1))
                signal = None
                if quality == "usable":
                    opening_count = sum(datetime.fromisoformat(bar["t"]) < start + timedelta(minutes=15)
                                        for bar in prefix)
                    signal = pullback(prefix, opening_count) if use_pullback else evaluate(prefix, opening_count)[0]
                if cache is not None:
                    cache[key] = quality, signal
            if quality != "usable":
                continue
            if signal:
                signals[hour] += 1
            if minute < resume_at.get(symbol, 0):
                filtered["cooldown"] += int(bool(signal))
                continue
            if confirm:
                previous = confirmations.pop(symbol, None)
                if signal and symbol not in positions:
                    confirmations[symbol] = (minute, signal)
                signal = follow_through(previous, minute, history[symbol])
                if not signal:
                    filtered["confirmation"] += int(previous is not None)
                    continue
            if not signal:
                continue
            if noise and not above_noise(signal, history[symbol]):
                filtered["noise"] += 1
                continue
            if breadth and not breadth_ok(market, stamp):
                filtered["weak_or_incomplete_breadth"] += 1
                continue
            if momentum and not strong_break(bars, stamp):
                filtered["weak_breakout"] += 1
                continue
            # Keep one entry available for the afternoon in the staggered scenario.
            entry_cap = (None if max_entries is None else
                         max_entries - int(staggered and stamp.time() < time(13)))
            if (symbol in positions or symbol in pending or pnl <= -DAILY_LOSS
                    or len(positions) + len(pending) >= max_positions
                    or (entry_cap is not None and entries + len(pending) >= entry_cap)):
                rejections[hour] += 1
                continue
            committed = sum(entry * qty for entry, _, _, qty in (*positions.values(), *pending.values()))
            order = plan(signal, STARTING_EQUITY + pnl, min(MAX_EXPOSURE - committed, position_budget))
            if order is None:
                rejections[hour] += 1
                continue
            if quick:
                limit = float(order["limit_price"])
                risk = limit - float(order["stop_loss"]["stop_price"])
                target = round(limit + 1.5 * risk, 2)
                if target - limit <= 2 * MODELED_COST_PER_SHARE_PER_SIDE + 1e-9:
                    filtered["cost_floor"] += 1
                    continue
                order["take_profit"]["limit_price"] = target
            setup_by_symbol[symbol] = signal["strategy"]
            pending[symbol] = (float(order["limit_price"]), float(order["stop_loss"]["stop_price"]),
                               float(order["take_profit"]["limit_price"]), order["qty"])
    return dict(filtered_signals=dict(filtered), signals_central=dict(signals), risk_rejections_central=dict(rejections),
                fills_central=dict(fills), exits_central=dict(exits), entries=entries,
                entries_after_an_exit=recycled, closed=closed, unclosed=sorted(positions),
                mean_hold_minutes=round(sum(hold_minutes) / len(hold_minutes), 1) if hold_minutes else None,
                trade_attribution=attribution,
                modeled_net_pnl=round(sum(trade["modeled_net_pnl"] for trade in attribution), 2),
                modeled_cost_per_share_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                realized_pnl=round(pnl, 2), realized_drawdown=round(drawdown, 2),
                return_pct=round(100 * pnl / STARTING_EQUITY, 3))


def history_batch(symbols, timeframe, start, end):
    params = dict(symbols=",".join(sorted(symbols)), timeframe=timeframe,
                  start=start.isoformat(), end=end.isoformat(), limit=10000,
                  feed="sip", adjustment="raw")
    data = api(DATA, "/v2/stocks/bars?" + urlencode(params))
    if data.get("next_page_token"):
        raise ValueError("Incomplete indicator history")
    return data.get("bars") or {}


def indicator_history(sessions):
    symbols = set(scan_symbols()) | {"SPY"}
    days = [date.fromisoformat(s) for s in sessions]
    daily = history_batch(symbols, "1Day", min(days) - timedelta(days=40), max(days))
    records = {s: {datetime.fromisoformat(b["t"]).astimezone(NY).date(): b
                   for b in rows} for s, rows in daily.items()}
    calendar = sorted(records.get("SPY", {}))
    openings = {}
    for day in calendar:
        if day >= max(days):
            continue
        start = datetime.combine(day, time(9, 30), NY)
        batch = history_batch(symbols, "5Min", start, start + timedelta(minutes=4))
        openings[day] = {s: rows[0]["v"] for s, rows in batch.items()
                         if len(rows) == 1 and datetime.fromisoformat(rows[0]["t"]) == start}
    return calendar, records, openings


def stocks_in_play(start, market, history):
    # Adapt Zarattini, Barbon & Aziz to existing long signals and risk limits.
    calendar, records, openings = history
    days = [d for d in calendar if d < start.date()][-15:]
    if len(days) != 15:
        raise ValueError("Missing reference sessions")
    metrics = {}
    for symbol, bars in market.items():
        try:
            rows = [records[symbol][d] for d in days]
            volumes = [openings[d][symbol] for d in days[1:]]
            first = [bars[start + timedelta(minutes=i)] for i in range(5)]
        except KeyError:
            continue
        if min(volumes) <= 0:
            continue
        atr = sum(max(b["h"], a["c"]) - min(b["l"], a["c"])
                  for a, b in zip(rows, rows[1:])) / 14
        ratio = sum(b["v"] for b in first) * 14 / sum(volumes)
        metrics[symbol] = dict(rvol=ratio, atr=atr,
                               liquid=sum(b["v"] for b in rows[1:]) >= 14_000_000,
                               bullish=first[-1]["c"] > first[0]["o"])
    ranked = sorted(metrics, key=lambda s: (-metrics[s]["rvol"], s))
    active = [s for s in ranked if metrics[s]["rvol"] >= 1]
    strict = [s for s in active if metrics[s]["atr"] > .50 and
              metrics[s]["liquid"] and metrics[s]["bullish"]]
    return metrics, active[:20], strict[:20]


def compare_sessions():
    history = indicator_history(SESSIONS)
    results = {}
    for session in SESSIONS:
        start, market, coverage = collect(date.fromisoformat(session))
        # Cache only immutable signal inputs within this session, never fills.
        cache = {}
        def replay(start, market, *args, **kwargs):
            return simulate(start, market, *args, cache=cache, **kwargs)
        results[session] = {"coverage": coverage, "baseline": replay(start, market, False),
                            "plus_pullback": replay(start, market, True),
                            "staggered_30min": replay(start, market, True, staggered=True),
                            "five_slots_25_entries": replay(
                                start, market, True, max_positions=5, max_entries=25,
                                position_budget=MAX_EXPOSURE / 5),
                            "five_slots_25_entries_30min": replay(
                                start, market, True, staggered=True, max_positions=5,
                                max_entries=25, position_budget=MAX_EXPOSURE / 5),
                            "five_slots_unlimited": replay(
                                start, market, True, max_positions=5, max_entries=None,
                                position_budget=MAX_EXPOSURE / 5)}
        for name, cooldown, confirm in (
            ("cooldown_30", 30, False), ("confirmed", 0, True),
            ("confirmed_cooldown_30", 30, True),
        ):
            results[session][name] = replay(
                start, market, True, max_positions=5, max_entries=None,
                position_budget=MAX_EXPOSURE / 5, cooldown=cooldown, confirm=confirm)
        results[session]["minute_atr_filter"] = replay(
            start, market, True, max_positions=5, max_entries=None,
            position_budget=MAX_EXPOSURE / 5, noise=True)
        # Fixed exploratory comparisons against five_slots_unlimited.
        for name, options in (
            ("universe_breadth", dict(breadth=True)),
            ("volume_breakout", dict(momentum=True)),
            ("quick_1_5R_5min", dict(quick=True)),
            ("selective_quick", dict(breadth=True, momentum=True, quick=True, cooldown=30)),
        ):
            results[session][name] = replay(
                start, market, True, max_positions=5, max_entries=None,
                position_budget=MAX_EXPOSURE / 5, **options)
        metrics, active, strict = stocks_in_play(start, market, history)
        for name, selected in (("opening_rvol", active), ("opening_rvol_atr_trend", strict)):
            subset = {s: bars for s, bars in market.items() if s in selected}
            result = replay(start, subset, True, max_positions=5,
                              max_entries=None, position_budget=MAX_EXPOSURE / 5)
            result.update(selected=selected, eligible_history=len(metrics))
            for trade in result["trade_attribution"]:
                trade.update(metrics[trade["symbol"]])
            results[session][name] = result
    return {"orders_submitted": 0, "sessions": results}


if __name__ == "__main__":
    import json
    print(json.dumps(compare_sessions(), sort_keys=True))

