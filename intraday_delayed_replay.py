"""Replay completed consolidated bars for diagnostics only."""

from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
from urllib.parse import urlencode

from intraday_engine import DATA, scan_symbols, api, completed_session_bars, evaluate


def replay_symbol(payload, start, cutoff):
    bars, reason = completed_session_bars(payload, start, cutoff)
    if reason != "usable":
        return {"status": reason, "signals": []}

    opening_end = start + timedelta(minutes=15)
    times = [datetime.fromisoformat(bar["t"]) for bar in bars]
    opening_count = sum(stamp < opening_end for stamp in times)
    signals = []
    for end_index in range(21, len(bars)):
        observed = times[end_index]
        if observed < opening_end:
            continue
        prefix, quality = completed_session_bars(
            {"bars": bars[:end_index + 1]}, start, observed + timedelta(minutes=1),
        )
        if quality != "usable":
            continue
        signal, _ = evaluate(prefix, opening_count=opening_count)
        if signal:
            signals.append({"bar_time": observed.isoformat(), **signal})
    return {"status": "replayed", "completed_bars": len(bars), "signals": signals}


def replay_delayed_sip(scan, now=None):
    result = {"mode": "historical_sip_replay", "orders_submitted": 0, "symbols": {}}
    if scan.get("status") != "scanned":
        return {**result, "status": "current_session_scan_unavailable"}

    now = now or datetime.now(timezone.utc)
    start = datetime.fromisoformat(scan["session"]["open"])
    cutoff = (now - timedelta(minutes=16)).replace(second=0, microsecond=0)
    if cutoff - start < timedelta(minutes=22):
        return {**result, "status": "waiting_for_delayed_bars"}
    result["cutoff"] = cutoff.isoformat()
    query = urlencode({"timeframe": "1Min", "start": start.isoformat(),
                       "end": cutoff.isoformat(), "limit": 500, "feed": "sip"})
    for symbol in scan_symbols():
        try:
            payload = api(DATA, f"/v2/stocks/{symbol}/bars?{query}")
        except HTTPError as exc:
            result["symbols"][symbol] = {"status": f"feed_http_{exc.code}", "signals": []}
            continue
        result["symbols"][symbol] = replay_symbol(payload, start, cutoff)
    return {**result, "status": "complete"}
