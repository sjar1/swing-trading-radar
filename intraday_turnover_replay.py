"""Compare Bot 2 strategies on completed SIP sessions. Market data GETs only."""

from collections import Counter
from datetime import date, datetime, time, timedelta
from urllib.error import HTTPError
from time import sleep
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


def follow_through(previous, minute, bars, delay=1):
    if not previous or previous[0] != minute - delay or len(bars) < delay:
        return None
    original = previous[1]
    price = float(bars[-1]["c"])
    if (not original["price"] < price <= 150 or float(bars[-1]["v"]) <= 0
            or any(float(bar["l"]) <= original["stop"] for bar in bars[-delay:])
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


def entry_report(trades):
    """Descriptive only. Never feed outcomes back into the signal."""
    groups = {}
    for trade in trades:
        tags = ["all", trade["setup"], "breadth_pass" if trade["breadth_pass"] else "breadth_fail_or_missing",
                "above_noise" if trade["above_noise"] else "inside_noise_or_missing",
                "strong_break" if trade["strong_break"] else "other_break"]
        for tag in tags:
            groups.setdefault(tag, []).append(trade)
    return {tag: dict(
        closed=len(rows), winners=sum(t["modeled_net_pnl"] > 0 for t in rows),
        stops=sum(t["exit_reason"] == "stop" for t in rows),
        stops_first_5_bars=sum(t["exit_reason"] == "stop" and t["holding_minutes"] < 5 for t in rows),
        opened_at_or_below_stop=sum(t["entry_open"] <= t["initial_stop"] for t in rows),
        net=round(sum(t["modeled_net_pnl"] for t in rows), 2),
        # Same fills, shares and exits. Optimistic sensitivity, no portfolio rerun.
        net_at_open=round(sum(t["modeled_net_pnl"] + (t["entry_price"] - t["entry_open"]) *
                              t["shares"] for t in rows), 2))
        for tag, rows in groups.items()}


def trial_market(day, extra=()):
    """Load raw data in small batches. Only the prefix can qualify an entry."""
    start = datetime.combine(day, time(9, 30), NY)
    symbols = sorted(set(scan_symbols()).union(extra))
    market = {}
    for i in range(0, len(symbols), 20):
        group = symbols[i:i + 20]
        batch = history_batch(group, "1Min", start, start + timedelta(minutes=389))
        for symbol in group:
            rows = batch.get(symbol, [])
            bars = {datetime.fromisoformat(b["t"]).astimezone(NY): b for b in rows}
            if len(bars) != len(rows):
                raise ValueError("Duplicate minute")
            market[symbol] = bars
    return start, market


def cohort(strategy, market, stamp, symbol):
    # Relative five-minute return versus the median of contemporaneous peers.
    from statistics import median
    prior = stamp - timedelta(minutes=5)
    returns = {s: float(b[stamp]["c"]) / float(b[prior]["c"]) - 1
               for s, b in market.items() if stamp in b and prior in b and float(b[prior]["c"]) > 0}
    if symbol not in returns or len(returns) < max(5, len(market) / 2):
        return "unknown"
    strength = "leader" if returns[symbol] > median(returns.values()) else "laggard"
    return strategy + "/" + strength


def eligible_groups(history):
    # Fixed before replay. Require positive pooled and recent after-cost outcomes.
    allowed = set()
    for group in {g for day in history for g in day} - {"unknown"}:
        samples = [v for day in history for v in day.get(group, [])]
        recent = [v for day in history[-5:] for v in day.get(group, [])]
        if (len(samples) >= 12 and sum(group in day for day in history) >= 4
                and sum(samples) > 0 and sum(recent) > 0):
            allowed.add(group)
    return allowed


def walk_forward():
    dates = [date(2026, 12, 7) - timedelta(days=i) for i in range(40)]
    dates = sorted([d for d in dates if d.weekday() < 5 and d not in
                    (date(2026, 11, 26), date(2026, 11, 27))][:20])
    history, records = [], {}
    for day in dates:
        start, market = trial_market(day)
        cache = {}
        allowed = eligible_groups(history)
        record = dict(warmup=len(history) < 5, allowed=sorted(allowed),
                      available=sum(bool(b) for b in market.values()), universe=len(market))
        if not record["available"]:
            raise ValueError("No market data")
        variants = {"control": None}
        if not record["warmup"]:
            variants.update(leader_noise="leader_noise", adaptive=allowed)
        for name, selector in variants.items():
            result = simulate(start, market, True, max_positions=5, max_entries=None,
                              position_budget=MAX_EXPOSURE / 5, no_chase=True,
                              cache=cache, label_groups=True, selector=selector)
            record[name] = result
        # Update only after all portfolios finish. Use control observations
        # even when the adaptive portfolio abstained.
        samples = {}
        for trade in record["control"]["trade_attribution"]:
            samples.setdefault(trade["cohort"], []).append(trade["modeled_net_pnl"])
        history.append(samples)
        records[day.isoformat()] = record
    return dict(days=records, universe_basis="current research list, historical minute bars",
                costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE, orders_submitted=0)


def pattern_signal(bars, style):
    """One-minute OHLCV proxies only. No assumptions about trade direction."""
    if len(bars) < 22:
        return None
    window = bars[-21:]
    last = window[-1]
    price = last["c"]
    span = last["h"] - last["l"]
    if not (10 <= price <= 150 and span > 0 and price > last["o"]
            and price >= last["l"] + .7 * span):
        return None
    base = window[:15]
    avg_vol = sum(b["v"] for b in base) / 15
    if avg_vol <= 0 or last["v"] < 1.2 * avg_vol:
        return None
    ceiling = max(b["h"] for b in base)
    floor = min(b["l"] for b in base)
    recent = window[15:-1]
    if style == "retest":
        # Earlier breakout, lower-volume retest, then renewed demand.
        if not (recent[0]["c"] > ceiling and recent[0]["v"] >= 1.5 * avg_vol
                and min(b["l"] for b in recent[1:]) <= ceiling
                and min(b["c"] for b in recent[1:]) >= ceiling
                and sum(b["v"] for b in recent[1:]) < 4 * recent[0]["v"]
                and price > max(b["h"] for b in recent[1:])):
            return None
    elif style == "reversal":
        # Failed breakdown followed by a close back through the prior bar.
        if not (min(b["l"] for b in recent[:-1]) >= floor
                and recent[-1]["l"] < floor and price > max(floor, recent[-1]["h"])):
            return None
    elif style == "compression":
        high = max(b["h"] for b in recent)
        low = min(b["l"] for b in recent)
        if not (high - low <= .45 * (ceiling - floor)
                and low > (ceiling + floor) / 2 and price > max(high, ceiling)
                and sum(b["v"] for b in recent) < 5 * avg_vol):
            return None
    else:
        raise ValueError(style)
    return dict(price=price, strategy=style)


def common_risk(signal, bars):
    if not signal:
        return None
    price = signal["price"]
    stop = min(b["l"] for b in bars[-3:])
    if not .04 <= round(price - stop, 8) <= .025 * price:
        return None
    return dict(signal, stop=stop)


def compression_pass(rule, bars, order):
    """Use only completed candles through the decision minute."""
    last = bars[-1]
    if rule == "volume":
        return last["v"] >= 2 * sum(b["v"] for b in bars[-6:-1]) / 5
    if rule == "pressure":
        # Volume-weighted close location, a proxy for buying pressure.
        recent = bars[-6:-1]
        return sum(b["v"] * (2*b["c"] - b["h"] - b["l"]) / (b["h"] - b["l"])
                   for b in recent if b["h"] > b["l"]) > .2 * sum(b["v"] for b in recent)
    if rule == "room":
        target = float(order["take_profit"]["limit_price"])
        return not any(last["c"] < b["h"] < target for b in bars[:-1])
    if rule == "price":
        return last["c"] < 20 or last["c"] >= 40
    raise ValueError(rule)


def compression_trial():
    # Explore on August/September. Reserve July for a separate check.
    records = {}
    for month, end in ((9, 29), (8, 28), (7, 29)):
        for number in range(1, end + 1):
            day = date(2026, month, number)
            if day.weekday() >= 5 or (month, number) in ((9, 7), (7, 3)):
                continue
            start, market = trial_market(day)
            cache = {}
            row = dict(available=sum(bool(b) for b in market.values()), universe=len(market))
            if not row["available"]:
                raise ValueError("Empty session")
            for name in ("compression", "pressure", "volume", "room", "price", "wait"):
                row[name] = simulate(start, market, True, max_positions=5, max_entries=None,
                                     position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                     cache=cache, style="compression", confirm=name == "wait",
                                     refinement=None if name in ("compression", "wait") else name)
            for delay in range(1, 6):
                for pressure in (False, True):
                    key = ("pressure_wait_" if pressure else "wait_") + str(delay)
                    if not pressure and delay == 1:
                        row[key] = row["wait"]
                        continue
                    row[key] = simulate(start, market, True, max_positions=5, max_entries=None,
                                        position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                        cache=cache, style="compression", confirm=True,
                                        delay=delay, pressure_at_signal=pressure)
            records[day.isoformat()] = row
    return dict(days=records, orders_submitted=0, costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                universe_basis="current research universe applied retrospectively")


def signal_trial():
    days = [date(2026, 10, 1) + timedelta(days=i) for i in range(28)]
    records = {}
    for day in days:
        if day.weekday() >= 5:
            continue
        start, market = trial_market(day)
        cache = {}
        row = dict(available=sum(bool(b) for b in market.values()), universe=len(market))
        if not row["available"]:
            raise ValueError("Empty session")
        for style in ("original", "matched", "retest", "reversal", "compression"):
            row[style] = simulate(start, market, True, max_positions=5, max_entries=None,
                                  position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                  cache=cache, style=style)
        records[day.isoformat()] = row
    return dict(days=records, orders_submitted=0, costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                universe_basis="current research universe applied retrospectively")


def exit_target(entry, stop, original, bars, mode):
    risk = entry - stop
    if mode in ("legacy", "trail"):
        return original
    if mode == "aligned":
        return round(entry + 3 * risk, 2)
    if mode not in ("volatility", "combined"):
        raise ValueError(mode)
    atr = sum(max(b["h"], a["c"]) - min(b["l"], a["c"])
              for a, b in zip(bars[-15:-1], bars[-14:])) / 14
    return round(entry + max(1.5 * risk, min(3 * risk, 4 * atr)), 2)


def next_stop(entry, initial, current, close, peak):
    # Ratchet only after a completed close at least one initial risk above entry.
    risk = entry - initial
    if close < entry + risk:
        return current
    protected = max(entry + 2 * MODELED_COST_PER_SHARE_PER_SIDE, peak - 1.5 * risk)
    return max(current, round(min(close - .01, protected), 2))


PROXIES = ("SPY", "QQQ", "DIA", "IWM")


def decision_context(stamp, symbol, market, indexes):
    prior = stamp - timedelta(minutes=15)
    def change(rows):
        return rows[stamp]["c"] / rows[prior]["c"] - 1
    peers = [change(rows) for s, rows in market.items()
             if s != symbol and stamp in rows and prior in rows and rows[prior]["c"] > 0]
    if len(peers) < max(5, .75 * (len(market)-1)):
        return None
    try:
        moves = {s: change(indexes[s]) for s in PROXIES}
        spy = [indexes["SPY"][prior + timedelta(minutes=i)]["c"] for i in range(16)]
        relative = change(market[symbol]) - moves["IWM"]
        volatility = sum((b/a-1)**2 for a,b in zip(spy,spy[1:]))**.5
    except (KeyError, ZeroDivisionError):
        return None
    return dict(as_of=stamp.isoformat(), returns=moves, advancing=sum(x>0 for x in moves.values()),
                breadth=sum(x>0 for x in peers)/len(peers), peers=len(peers),
                relative=relative, volatility=volatility)


def exposure(rule, ctx):
    if rule == "control":
        return 1
    if ctx is None:
        return 0
    trend = ctx["advancing"] >= 3 and ctx["returns"]["IWM"] > 0
    broad = ctx["breadth"] >= .5
    leader = ctx["relative"] > 0
    calm = ctx["volatility"] <= .003
    if rule == "scaled":
        if not leader or ctx["advancing"] <= 1 or ctx["breadth"] < .35:
            return 0
        return 1 if trend and broad and calm else .5
    return int({"trend":trend, "broad":broad, "leader":leader, "calm":calm,
                "strict":trend and broad and leader and calm}[rule])


def breakout_checks(bars):
    # Last bar confirms the breakout in the preceding bar.
    prior, breakout, confirm = bars[-22:-2], bars[-2], bars[-1]
    level = max(b["h"] for b in prior)
    hold = confirm["l"] >= level
    finish = confirm["c"] > breakout["h"] and confirm["c"] >= (
        confirm["l"] + .7 * (confirm["h"] - confirm["l"]))
    volume = confirm["v"] >= .5 * breakout["v"]
    return dict(level=level, hold=hold, finish=finish, volume=volume,
                combined=hold and finish and volume)


def label_reversal(trade, rows):
    # Post-replay only, including observations after a trade has exited.
    first = datetime.fromisoformat(trade["entry_time"])
    for i in range(5):
        bar = rows.get(first + timedelta(minutes=i))
        if bar is None:
            return None
        if bar["c"] < trade["breakout_checks"]["level"]:
            return True
    return False


def quote_pair(symbol, stamp, feed="sip"):
    # Score on the last quote strictly before the decision. The first update
    # after it is reserved for fill sensitivity, never for signal selection.
    params = dict(start=(stamp-timedelta(seconds=5)).isoformat(),
                  end=(stamp+timedelta(seconds=2)).isoformat(), feed=feed,
                  limit=10000, sort="asc")
    try:
        data = historical_get(f"/v2/stocks/{symbol}/quotes?" + urlencode(params))
    except HTTPError as exc:
        if exc.code == 403:
            return None, None, "historical_quotes_denied"
        raise
    if data.get("next_page_token"):
        return None, None, "truncated"
    return split_quotes(data.get("quotes") or [], stamp)


def split_quotes(rows, stamp):
    before = after = None
    for q in rows:
        delta = (datetime.fromisoformat(q["t"])-stamp).total_seconds()
        if -5 <= delta < 0:
            before = q
        if 0 < delta <= 2:
            after = q
            break
    def valid(q):
        return q and 0 < q.get("bp",0) < q.get("ap",0) and min(q.get("as",0),q.get("bs",0)) > 0
    if not valid(before):
        return None, None, "no_valid_prior"
    return before, after if valid(after) else None, "ok" if valid(after) else "no_valid_update"


def score_entry(entry, stop, target, qty, prior, history):
    # Historical gross payoff in units of initial risk, shrunk toward zero.
    risk = entry-stop
    bucket = (entry >= 20, (target-entry)/risk >= 2)
    local = [v for key,v in history if key == bucket]
    pooled = sum(v for _,v in history)/(len(history)+20)
    expected = (sum(local)+20*pooled)/(len(local)+20)
    spread = round(prior["ap"]-prior["bp"], 6)
    # Conservative round-trip budget, one spread plus half a cent per side.
    cost = max(2*MODELED_COST_PER_SHARE_PER_SIDE, spread+.01)
    return dict(samples=len(history), bucket_samples=len(local), spread=spread,
                cost=round(cost,6), expected_net=round(qty*(risk*expected-cost),4),
                net_per_risk=round(expected-cost/risk,6),
                midpoint_limit=min(entry, int(round((prior["ap"]+prior["bp"])*50,6))/100))


def rank_entry(candidate, history):
    """Score before allocation. Pool sparse groups and normalize costs by risk."""
    c = candidate
    risk = c["entry"] - c["stop"]
    ratio = (c["target"]-c["entry"])/risk
    cost = max(.02, round(c["ask"]-c["bid"]+.01, 6))
    group = (ratio >= 2, cost/risk <= .20, c["entry"] >= 20)
    pooled = sum(v for _,v in history)/(len(history)+20)
    # Partial pooling across individual characteristics avoids tiny joint cells.
    estimates = []
    for i, flag in enumerate(group):
        values = [v for key,v in history if key[i] == flag]
        estimates.append((sum(values)+20*pooled)/(len(values)+20))
    gross = sum(estimates)/len(estimates)
    net = gross-cost/risk
    return dict(group=group, cost=cost, samples=len(history), score=round(net,6),
                expected_dollars=round(net*risk*c["qty"],4),
                positive=len(history)>=20 and net>0)


def rank_batch(batch, history):
    """Never compare candidates from different decision timestamps."""
    if len({c["decision"] for c in batch}) > 1:
        raise ValueError("Mixed decision times")
    for c in batch:
        c.update(rank_entry(c,history))
    batch.sort(key=lambda c:(-c["score"],c["symbol"]))
    for i,c in enumerate(batch,1):
        c["rank"] = i


def coverage_trial(status,bars,start,stamp):
    # Research only. Never insert synthetic prices or bypass malformed timestamps.
    if status not in ("gapped_recent_signal_window","insufficient_opening_range_coverage"):
        return False
    times = [datetime.fromisoformat(b["t"]) for b in bars]
    elapsed = int((stamp-start).total_seconds()/60)
    if len(times)<23 or times[-1]!=stamp or (len(times)-1)*5 < elapsed*4:
        return False
    if times[-6]!=stamp-timedelta(minutes=5):
        return False
    if status=="insufficient_opening_range_coverage":
        return times[-23]==stamp-timedelta(minutes=22) and sum(t<start+timedelta(minutes=15) for t in times)>=10
    return times[-23]>=stamp-timedelta(minutes=23)


def breakout_trial_pass(checks,bar):
    return (bar["c"]>checks["level"] and
            sum(bool(checks[k]) for k in ("hold","finish","volume"))>=2)


def second_confirmation(bars, signal, second):
    # Compare the second close to the original breakout. Both minutes must hold.
    if not second or bars[-1]["l"] < breakout_checks(bars)["level"]:
        return None
    if not breakout_checks(bars[:-1]+[second])["combined"]:
        return None
    full = bars+[second]
    confirmed = follow_through((0,signal),2,full,delay=2)
    if not confirmed or second["c"] <= bars[-1]["c"]:
        return None
    order = plan(confirmed, STARTING_EQUITY, MAX_EXPOSURE/5)
    if not order:
        return None
    entry = round(confirmed["price"],2)
    stop = float(order["stop_loss"]["stop_price"])
    if entry > stop:
        return dict(entry=entry, stop=stop, qty=order["qty"], trial="second_minute",
                    target=exit_target(entry,stop,None,full,"volatility"))


def opportunities(start, market, counts=None, compare=False):
    counts = counts if counts is not None else Counter()
    # Independent of holdings, capacity, future fills and portfolio decisions.
    by_time = {}
    for symbol, rows in market.items():
        bars = []
        for stamp, bar in sorted(rows.items()):
            bars.append(bar)
            if not time(9, 45) <= stamp.time() < time(15, 14) or len(bars)<23:
                continue
            signal = pattern_signal(bars[-23:-1], "compression")
            if not signal:
                continue
            counts["pattern"] += 1
            if not compression_pass("pressure",bars[-23:-1],None):
                continue
            counts["pressure"] += 1
            decision = stamp + timedelta(minutes=1)
            status = completed_session_bars({"bars":bars},start,decision)[1]
            if status == "usable":
                status = completed_session_bars({"bars":bars[:-1]},start,stamp)[1]
            covered = status == "usable"
            if not covered:
                counts["bars_"+status] += 1
                if not compare or not coverage_trial(status,bars,start,stamp):
                    continue
                counts["bars_recovered"] += 1
            else:
                counts["coverage"] += 1
            signal = common_risk(signal,bars[:-1])
            if not signal:
                continue
            checks = breakout_checks(bars)
            if covered:
                counts["risk"] += 1
                if not checks["combined"]:
                    failed = [k for k in ("hold","finish","volume") if not checks[k]]
                    counts["failed_"+"_".join(failed)] += 1
                    if compare and decision.time()<time(15,14):
                        delayed = second_confirmation(bars,signal,rows.get(decision))
                        if delayed:
                            later = decision + timedelta(minutes=1)
                            by_time.setdefault(later,[]).append(dict(delayed,symbol=symbol,decision=later.isoformat()))
            if not checks["combined"] and not (compare and breakout_trial_pass(checks,bars[-1])):
                continue
            baseline = covered and checks["combined"]
            if baseline:
                counts["breakout"] += 1
            confirmed = follow_through((0,signal),1,bars)
            if not confirmed:
                continue
            if baseline:
                counts["confirmation"] += 1
            order = plan(confirmed,STARTING_EQUITY,MAX_EXPOSURE/5)
            if not order:
                continue
            entry = round(confirmed["price"],2)
            stop = float(order["stop_loss"]["stop_price"])
            if entry <= stop:
                continue
            target = exit_target(entry,stop,None,bars,"volatility")
            by_time.setdefault(decision,[]).append(dict(symbol=symbol,decision=decision.isoformat(),
                                                       entry=entry,stop=stop,target=target,qty=order["qty"]))
            if not baseline:
                by_time[decision][-1]["trial"] = ("breakout" if covered else
                    "coverage" if checks["combined"] else "both")
    return by_time


def shadow_result(c, rows, stamp, post):
    # A quote crossing is a sensitivity check, not proof of execution.
    if post is None:
        return dict(outcome="missing_update")
    if not c["stop"] < post["ap"] <= c["entry"]:
        return dict(outcome="ask_outside_limit")
    if stamp not in rows:
        return dict(outcome="missing_bar")
    if not c["stop"] < rows[stamp]["o"] <= c["entry"]:
        return dict(outcome="open_outside_limit")
    for i in range(390):
        now = stamp + timedelta(minutes=i)
        bar = rows.get(now)
        if not bar:
            return dict(outcome="missing_bar")
        # Do not credit an entry-minute high that may precede the quote.
        high = bar["h"] if i else c["entry"]
        reason, price = exit_on_bar(bar["o"],bar["l"],high,c["stop"],c["target"],
                                    False,now.time()>=time(15,30))
        if reason:
            gross = price-c["entry"]
            return dict(outcome=reason,exit_minute=now.isoformat(),
                        gross_r=gross/(c["entry"]-c["stop"]),
                        net=round((gross-c["cost"])*c["qty"],2))
    return dict(outcome="unresolved")


def penny_trial(c, history):
    """Independent research arm. Only use quotes available before the decision."""
    e, stop, ask = (round(c[k]*100) for k in ("entry","stop","ask"))
    if c["bid"] > c["entry"] or ask != e+1 or c["ask"] != ask/100:
        return None
    if not stop < e or ask/100 >= c["target"]:
        return None
    qty = min(c["qty"]*(e-stop)//(ask-stop), c["qty"]*e//ask)
    if qty < 1:
        return None
    trial = dict(c, entry=ask/100, qty=qty)
    return dict(entry=trial["entry"], qty=qty, **rank_entry(trial,history))


def learning_day(start, market, history, indexes=None):
    ledger = []
    updates = []
    original = [((key[2],key[0]),v) for key,v in history]
    for stamp,batch in sorted(opportunities(start,market).items()):
        scored, later = [], {}
        for c in batch:
            if indexes is not None:
                c["market"] = decision_context(stamp-timedelta(minutes=1), c["symbol"], market, indexes)
            pre,post,status = quote_pair(c["symbol"],stamp)
            c["quote_status"] = status
            if not pre:
                c["outcome"] = "missing_prior"
                ledger.append(c)
                continue
            c.update(bid=pre["bp"],ask=pre["ap"])
            old = score_entry(c["entry"],c["stop"],c["target"],c["qty"],pre,original)
            c["old_positive"] = len(history)>=20 and old["expected_net"]>0
            scored.append(c)
            later[c["symbol"]] = post
        rank_batch(scored,history)
        for c in scored:
            trial = penny_trial(c,history)
            post = later[c["symbol"]]
            rows = market[c["symbol"]]
            c.update(shadow_result(c,rows,stamp,post))
            if post:
                c["post_ask"] = post["ap"]
                c["ask_state"] = ("above_limit" if post["ap"] > c["entry"] else
                                  "at_or_below_stop" if post["ap"] <= c["stop"] else "inside")
            if trial:
                trial.update(shadow_result(dict(c,**trial),rows,stamp,post))
                c["penny_trial"] = trial
            if "gross_r" in c:
                updates.append((c["group"],c["gross_r"]))
            ledger.append(c)
    return dict(samples_before=len(history),samples_added=len(updates),candidates=ledger), updates


def learning_trial():
    records, history = {}, []
    for month,end,holiday in ((1,31,19),(2,28,16),(3,27,0),(4,29,3),(5,31,25),
                              (6,29,19),(7,29,3),(8,28,0),(9,29,7),(10,30,0),(11,30,26)):
        for number in range(1,end+1):
            day = date(2026,month,number)
            if day.weekday()>=5 or number==holiday or day in (date(2026,1,1),date(2026,11,27)):
                continue
            start,market = trial_market(day, PROXIES)
            indexes = {s:market.pop(s) for s in PROXIES}
            if not any(market.values()):
                raise ValueError("Empty session")
            record, updates = learning_day(start,market,history,indexes)
            records[day.isoformat()] = record
            # Include skipped opportunities, but never update within the session.
            history.extend(updates)
    return dict(days=records, orders_submitted=0, version=2, evaluation_months=[10,11],
                checkpoint=dict(through=max(records),history=history),
                scope="Independent simulated candidates, no portfolio allocation or broker writes")


def score_trial():
    # Matched opportunity analysis. Keep the underlying portfolio intact.
    records, history = {}, []
    for month,end,holiday in ((1,31,19),(2,28,16),(3,27,0),(4,29,3),(5,31,25),
                              (6,29,19),(7,29,3),(8,28,0),(9,29,7),(10,30,0),(11,30,26)):
        for number in range(1,end+1):
            day = date(2026,month,number)
            if day.weekday()>=5 or number==holiday or day in (date(2026,1,1),date(2026,11,27)):
                continue
            start, market = trial_market(day)
            if not any(market.values()):
                raise ValueError("Empty session")
            result = simulate(start, market, True, max_positions=5, max_entries=None,
                              position_budget=MAX_EXPOSURE/5, no_chase=True,
                              style="compression", confirm=True, pressure_at_signal=True,
                              exit_mode="volatility", breakout_rule="combined")
            if result["unclosed"]:
                raise ValueError("Unresolved position")
            today = []
            trades = sorted(result["trade_attribution"], key=lambda t:t["entry_time"])
            for t in trades:
                stamp = datetime.fromisoformat(t["entry_time"])
                entry, stop, target, qty = (t[k] for k in ("entry_price","initial_stop","target","shares"))
                risk = entry-stop
                pre, post, status = quote_pair(t["symbol"],stamp)
                t["quote_status"] = status
                if pre:
                    score = score_entry(entry, stop, target, qty, pre, history)
                    t.update(score)
                    t["eligible"] = len(history)>=20 and score["expected_net"]>0
                    t["cost_net"] = round(t["gross_pnl"]-qty*score["cost"],2)
                    if post:
                        t["ask_cross"] = stop < post["ap"] <= entry
                        t["mid_cross"] = stop < post["ap"] <= score["midpoint_limit"]
                        t["mid_net"] = round(t["cost_net"]+qty*(entry-score["midpoint_limit"]),2)
                today.append(((entry>=20,(target-entry)/risk>=2), t["gross_pnl"]/qty/risk))
            ranked = sorted((t for t in trades if "expected_net" in t),
                            key=lambda t:-t["net_per_risk"])
            for rank,t in enumerate(ranked,1):
                t["daily_rank_review_only"] = rank
            records[day.isoformat()] = dict(trades=trades, samples=len(history))
            history.extend(today)
    return dict(days=records, orders_submitted=0, evaluation_months=[10,11],
                scope="Matched baseline trades only. Quote crosses approximate fills. Rankings are retrospective.")


def breakout_trial():
    records = {}
    windows = ((9,29,7),(8,28,0),(7,29,3),(6,29,19),(5,31,25),(4,29,3),(3,27,0),
               (2,28,16),(1,31,19))
    for month, end, holiday in windows:
        for number in range(1, end+1):
            day = date(2026, month, number)
            if day.weekday() >= 5 or number == holiday or day == date(2026,1,1):
                continue
            start, market = trial_market(day)
            cache = {}
            row = dict(available=sum(bool(b) for b in market.values()), universe=len(market))
            if not row["available"]:
                raise ValueError("Empty session")
            for rule in ("control", "hold", "finish", "volume", "combined"):
                result = simulate(start, market, True, max_positions=5, max_entries=None,
                                  position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                  cache=cache, style="compression", confirm=True,
                                  pressure_at_signal=True, exit_mode="volatility", breakout_rule=rule)
                for trade in result["trade_attribution"]:
                    trade["reversal_5m"] = label_reversal(trade, market[trade["symbol"]])
                row[rule] = result
            records[day.isoformat()] = row
    return dict(days=records, orders_submitted=0, costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                replication_months=[1,2], universe_basis="current research list applied retrospectively")


def regime_trial():
    records = {}
    for month, end, holiday in ((9,29,7),(8,28,0),(7,29,3),(6,29,19),(5,31,25),(4,29,3),(3,27,0)):
        for number in range(1, end + 1):
            day = date(2026, month, number)
            if day.weekday() >= 5 or number == holiday:
                continue
            start, market = trial_market(day, PROXIES)
            indexes = {s:market.pop(s) for s in PROXIES}
            row = dict(available=sum(bool(b) for b in market.values()), universe=len(market),
                       benchmark_bars={s:len(b) for s,b in indexes.items()})
            if not row["available"] or not all(indexes.values()):
                raise ValueError("Empty session or benchmark")
            cache = {}
            for rule in ("control","trend","broad","leader","calm","strict","scaled"):
                row[rule] = simulate(start, market, True, max_positions=5, max_entries=None,
                                     position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                     cache=cache, style="compression", confirm=True,
                                     pressure_at_signal=True, exit_mode="volatility",
                                     regime=rule, indexes=indexes)
            records[day.isoformat()] = row
    return dict(days=records, orders_submitted=0, costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                replication_months=[3,4], universe_basis="current research list applied retrospectively")


def exit_trial():
    records = {}
    for month, end, holiday in ((9,29,7),(8,28,0),(7,29,3),(6,29,19),(5,31,25)):
        for number in range(1, end + 1):
            day = date(2026, month, number)
            if day.weekday() >= 5 or number == holiday:
                continue
            start, market = trial_market(day)
            cache = {}
            row = dict(available=sum(bool(b) for b in market.values()), universe=len(market))
            if not row["available"]:
                raise ValueError("Empty session")
            for mode in ("legacy", "aligned", "trail", "volatility", "combined"):
                row[mode] = simulate(start, market, True, max_positions=5, max_entries=None,
                                     position_budget=MAX_EXPOSURE / 5, no_chase=True,
                                     cache=cache, style="compression", confirm=True,
                                     pressure_at_signal=True, exit_mode=mode)
            records[day.isoformat()] = row
    return dict(days=records, orders_submitted=0, costs_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                replication_months=[5,6], universe_basis="current research list applied retrospectively")


def simulate(start, market, use_pullback, staggered=False,
             max_positions=2, max_entries=5, position_budget=MAX_EXPOSURE, *, cooldown=0, confirm=False, noise=False, cache=None,
             breadth=False, momentum=False, quick=False, audit=False, no_chase=False,
             label_groups=False, selector=None, style="original", refinement=None,
             delay=1, pressure_at_signal=False, exit_mode=None,
             regime=None, indexes=None, breakout_rule=None):
    if breakout_rule and (not confirm or delay != 1 or style != "compression"):
        raise ValueError("Expected one-minute compression confirmation")
    observations = {}
    initial_stops = {}
    if delay not in range(1, 6):
        raise ValueError("Expected 1 to 5 minutes")
    details = {}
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
                    if audit:
                        details[symbol].update(entry_open=opened, initial_stop=stop)
                    initial_stops[symbol] = stop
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
                        **(observations.pop(symbol) if regime or breakout_rule else {}),
                        "symbol": symbol, "setup": setup_by_symbol[symbol],
                        **(details.pop(symbol) if audit or label_groups else {}),
                        "entry_time": (start + timedelta(minutes=entered_at[symbol])).isoformat(),
                        "exit_time": stamp.isoformat(), "exit_reason": exit_reason,
                        **(dict(initial_stop=initial_stops[symbol], final_stop=stop,
                                target=target) if exit_mode else {}),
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
                    if exit_mode in ("trail", "combined"):
                        raised = next_stop(entry, initial_stops[symbol], stop, float(bar["c"]),
                                           excursions[symbol][1])
                        positions[symbol] = entry, raised, target, qty
            history[symbol].append(bar)
        if not time(9, 45) <= stamp.time() < time(15, 14):
            continue
        for symbol, bars in market.items():
            if stamp not in bars:
                continue
            if exit_mode:
                # Only potential breakouts and pending confirmations need prefix validation.
                if ((symbol, minute) not in confirmations
                        and not pattern_signal(history[symbol], style)):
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
            # Cache contains only the original signal and data quality.
            if style != "original":
                if style != "matched":
                    signal = pattern_signal(history[symbol], style)
                signal = common_risk(signal, history[symbol])
            if signal:
                signals[hour] += 1
            if minute < resume_at.get(symbol, 0):
                filtered["cooldown"] += int(bool(signal))
                continue
            if confirm:
                previous = confirmations.pop((symbol, minute), None)
                if signal and symbol not in positions:
                    # Lock pressure at the breakout. Never use later candles to qualify it.
                    if not pressure_at_signal or compression_pass("pressure", history[symbol], None):
                        confirmations[symbol, minute + delay] = (minute, signal)
                    else:
                        filtered["pressure_at_signal"] += 1
                # Quality already requires 21 contiguous minutes. Reject any
                # intervening stop touch, even if price subsequently recovers.
                signal = follow_through(previous, minute, history[symbol], delay)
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
            if regime:
                ctx = decision_context(stamp, symbol, market, indexes)
                scale = exposure(regime, ctx)
                if not scale:
                    filtered["missing_context" if ctx is None else "market_rule"] += 1
                    continue
                order["qty"] = int(order["qty"] * scale)
                if not order["qty"]:
                    filtered["below_one_share"] += 1
                    continue
                observations[symbol] = dict(market_context=ctx, size_fraction=scale)
            if breakout_rule:
                checks = breakout_checks(history[symbol])
                if breakout_rule != "control" and not checks[breakout_rule]:
                    filtered["breakout_" + breakout_rule] += 1
                    continue
                observations.setdefault(symbol, {})["breakout_checks"] = checks
            if refinement and not compression_pass(refinement, history[symbol], order):
                filtered[refinement] += 1
                continue
            if label_groups:
                group = cohort(signal["strategy"], market, stamp, symbol)
                if selector == "leader_noise":
                    if not group.endswith("/leader") or not above_noise(signal, history[symbol]):
                        filtered["leader_noise"] += 1
                        continue
                elif selector is not None and group not in selector:
                    filtered["no_positive_history"] += 1
                    continue
                details[symbol] = dict(cohort=group)
            if no_chase:
                # Keep sizing and exits fixed to isolate a stricter limit.
                cap = round(signal["price"], 2)
                if cap <= float(order["stop_loss"]["stop_price"]):
                    filtered["no_room"] += 1
                    continue
                order["limit_price"] = cap
            if audit:
                details[symbol] = dict(details.get(symbol, {}), signal_bar=stamp.isoformat(), signal_price=signal["price"],
                                       breadth_pass=breadth_ok(market, stamp),
                                       above_noise=above_noise(signal, history[symbol]),
                                       strong_break=strong_break(bars, stamp))
            if quick:
                limit = float(order["limit_price"])
                risk = limit - float(order["stop_loss"]["stop_price"])
                target = round(limit + 1.5 * risk, 2)
                if target - limit <= 2 * MODELED_COST_PER_SHARE_PER_SIDE + 1e-9:
                    filtered["cost_floor"] += 1
                    continue
                order["take_profit"]["limit_price"] = target
            if exit_mode:
                order["take_profit"]["limit_price"] = exit_target(
                    float(order["limit_price"]), float(order["stop_loss"]["stop_price"]),
                    float(order["take_profit"]["limit_price"]), history[symbol], exit_mode)
            setup_by_symbol[symbol] = signal["strategy"]
            pending[symbol] = (float(order["limit_price"]), float(order["stop_loss"]["stop_price"]),
                               float(order["take_profit"]["limit_price"]), order["qty"])
    return dict(**({"entry_quality": entry_report(attribution)} if audit else {}),
                filtered_signals=dict(filtered), signals_central=dict(signals), risk_rejections_central=dict(rejections),
                fills_central=dict(fills), exits_central=dict(exits), entries=entries,
                entries_after_an_exit=recycled, closed=closed, unclosed=sorted(positions),
                mean_hold_minutes=round(sum(hold_minutes) / len(hold_minutes), 1) if hold_minutes else None,
                trade_attribution=attribution,
                modeled_net_pnl=round(sum(trade["modeled_net_pnl"] for trade in attribution), 2),
                modeled_cost_per_share_per_side=MODELED_COST_PER_SHARE_PER_SIDE,
                realized_pnl=round(pnl, 2), realized_drawdown=round(drawdown, 2),
                return_pct=round(100 * pnl / STARTING_EQUITY, 3))


def history_batch(symbols, timeframe, start, end, feed="sip"):
    params = dict(symbols=",".join(sorted(symbols)), timeframe=timeframe,
                  start=start.isoformat(), end=end.isoformat(), limit=10000,
                  feed=feed, adjustment="raw")
    data = historical_get("/v2/stocks/bars?" + urlencode(params))
    if data.get("next_page_token"):
        raise ValueError("Incomplete indicator history")
    return data.get("bars") or {}


def historical_get(path):
    # Pace historical reads independently of the broker and live scanner.
    sleep(.55)
    for attempt in range(5):
        try:
            return api(DATA, path)
        except HTTPError as exc:
            if attempt == 4 or exc.code not in (429, 502, 503, 504):
                raise
            retry = (exc.headers or {}).get("Retry-After", "")
            wait = int(retry) if retry.isdigit() else 0
            sleep(max(wait, 60 if exc.code == 429 else 2 ** attempt))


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
                                start, market, True, audit=True, max_positions=5, max_entries=None,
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
            ("signal_price_limit", dict(no_chase=True, audit=True)),
            ("confirmed_signal_limit", dict(no_chase=True, confirm=True, audit=True)),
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
