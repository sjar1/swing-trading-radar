"""Isolated intraday PAPER engine. Dry-run by default; never contacts live trading."""
import json, math, os, urllib.request
from datetime import datetime, timedelta, timezone, time
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.error import HTTPError
from intraday_calendar import verify_clock, CalendarBlocked

PAPER="https://paper-api.alpaca.markets"
DATA="https://data.alpaca.markets"
OUT=Path("docs/data/intraday_engine.json")
SYMBOLS=("BOX","GTLB","HIMS","PUBM","SHAK","UPST")
NY=ZoneInfo("America/New_York")
RISK=25.0
DAILY_LOSS=100.0
MAX_EXPOSURE=2000.0
MAX_POSITIONS=5

def scan_symbols():
    universe = os.getenv("BOT2_RESEARCH_UNIVERSE")
    if not universe:
        return SYMBOLS
    report = json.loads(Path(universe).read_text())
    if report["session"] != datetime.now(NY).date().isoformat():
        raise ValueError("Stale Bot 2 research universe")
    eligible = report["eligible"]
    if not eligible:
        raise ValueError("No verified small- or mid-cap research symbols")
    return tuple(eligible)


def api(base,path):
    if base not in (PAPER,DATA) or not path.startswith("/") or "://" in path:
        raise ValueError("Invalid API endpoint")
    headers={"APCA-API-KEY-ID":os.environ["ALPACA_INTRADAY_API_KEY"],
             "APCA-API-SECRET-KEY":os.environ["ALPACA_INTRADAY_API_SECRET"]}
    req=urllib.request.Request(base+path,headers=headers,method="GET")
    with urllib.request.urlopen(req,timeout=15) as response:
        return json.loads(response.read())

def finite(value):
    try:
        n=float(value)
        return n if math.isfinite(n) else None
    except (TypeError,ValueError):
        return None

def completed_session_bars(payload, start, end):
    """Require observed opening coverage and contiguous recent trade bars."""
    if not isinstance(payload, dict) or payload.get("next_page_token"):
        return [], "bar_payload_incomplete"
    bars = payload.get("bars")
    if bars is None or bars == []:
        return [], "insufficient_completed_bars"
    if not isinstance(bars, list):
        return [], "invalid_bar_payload"

    completed, times = [], []
    try:
        for bar in bars:
            stamp = datetime.fromisoformat(bar["t"])
            if stamp.utcoffset() is None or stamp < start or stamp > end:
                return [], "bar_outside_session"
            if stamp < end:
                completed.append(bar)
                times.append(stamp)
    except (TypeError, KeyError, ValueError):
        return [], "invalid_bar_timestamp"

    if len(times) < 22:
        return [], "insufficient_completed_bars"
    if (end - times[-1]).total_seconds() > 180:
        return [], "stale_completed_bars"
    if any((b - a).total_seconds() <= 0 or (b - a).total_seconds() % 60 != 0
           for a, b in zip(times, times[1:])):
        return [], "unordered_or_unaligned_bars"
    opening_end = start + timedelta(minutes=15)
    opening_count = sum(stamp < opening_end for stamp in times)
    if opening_count < 12:
        return [], "insufficient_opening_range_coverage"
    elapsed_minutes = int((times[-1] - start).total_seconds() // 60) + 1
    if len(times) * 5 < elapsed_minutes * 4:
        return [], "insufficient_session_coverage"
    recent = times[-21:]
    if any((b - a).total_seconds() != 60 for a, b in zip(recent, recent[1:])):
        return [], "gapped_recent_signal_window"
    return completed, "usable"


def evaluate(bars, opening_count=15):
    """Use only observed bars within the opening and recent signal windows."""
    if len(bars)<22: return None,"insufficient_bars"
    rows=[]
    for b in bars:
        o,h,l,c,v=(finite(b.get(k)) for k in ("o","h","l","c","v"))
        if None in (o,h,l,c,v) or min(o,h,l,c)<=0 or v<0 or not l<=min(o,c)<=max(o,c)<=h:
            return None,"invalid_bars"
        rows.append((o,h,l,c,v))
    last=rows[-1]; price=last[3]
    if not 10<=price<=150: return None,"price_filter"
    if sum(r[4] for r in rows[-5:])<=0: return None,"no_volume"
    opening=max(r[1] for r in rows[:opening_count])
    total_volume=sum(r[4] for r in rows)
    vwap=sum(((r[1]+r[2]+r[3])/3)*r[4] for r in rows)/total_volume if total_volume else 0
    prior_volume=sum(r[4] for r in rows[-21:-1])/20
    if prior_volume<=0 or last[4]<1.15*prior_volume: return None,"volume_filter"
    if price<=vwap: return None,"below_vwap"
    strategy=None
    if price>opening and rows[-2][3]<=opening:
        strategy="opening_range_breakout"
        stop=min(rows[-3][2],opening)
    elif rows[-2][3]<=vwap and price>vwap and price>rows[-6][3]:
        strategy="vwap_reclaim"
        stop=min(r[2] for r in rows[-5:])
    else: return None,"no_setup"
    if not 0<price-stop<=price*0.025: return None,"stop_distance"
    return {"strategy":strategy,"price":price,"stop":stop,"vwap":round(vwap,4)}, "qualified"

def plan(signal,equity,remaining_exposure):
    price=signal["price"]; stop=signal["stop"]
    # Conservative limit-entry buffer; size to the maximum permitted entry.
    limit=round(price*1.001,2)
    stop=round(stop,2)
    if limit<=stop or stop<=0: return None
    per_share=limit-stop
    qty=math.floor(min(RISK/per_share,remaining_exposure/limit, equity*0.20/limit))
    if qty<1: return None
    target=round(limit+3*per_share,2)
    return {"qty":qty,"limit_price":f"{limit:.2f}","stop_loss":{"stop_price":f"{stop:.2f}"},
            "take_profit":{"limit_price":f"{target:.2f}"}}

def gate(account,positions,orders,now):
    if now.weekday()>4 or not time(9,45)<=now.time()<time(15,15): return "outside_entry_window"
    if account.get("status")!="ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"): return "account_blocked"
    equity=finite(account.get("equity")); last=finite(account.get("last_equity"))
    if equity is None or last is None or equity<=0: return "invalid_equity"
    if equity-last<=-DAILY_LOSS: return "daily_loss_limit"
    if finite(account.get("cash")) is None: return "invalid_cash"
    if len(positions)+len([o for o in orders if o.get("side")=="buy"])>=MAX_POSITIONS: return "position_limit"
    return None

def main():
    now=datetime.now(NY)
    result={"generated_at":datetime.now(timezone.utc).isoformat(),"mode":"PAPER_DRY_RUN",
            "signals":[],"diagnostics":[],"orders_submitted":0}
    try:
        if not all(os.getenv(k) for k in ("ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET")):
            result["status"]="missing_paper_credentials"; return
        clock=api(PAPER,"/v2/clock")
        from urllib.parse import urlencode
        calendar_query=urlencode({"start":now.date().isoformat(),"end":now.date().isoformat()})
        calendar_days=api(PAPER,"/v2/calendar?"+calendar_query)
        if not isinstance(calendar_days,list) or len(calendar_days)!=1:
            result["status"]="calendar_unavailable"; return
        try:
            session=verify_clock(calendar_days[0],clock,now)
        except CalendarBlocked:
            result["status"]="calendar_unverified"; return
        result["session"]=session
        if not session["entry_allowed"]:
            result["status"]="market_closed" if not clock["is_open"] else "outside_calendar_entry_window"
            return
        account=api(PAPER,"/v2/account")
        positions=api(PAPER,"/v2/positions")
        orders=api(PAPER,"/v2/orders?status=open&limit=500")
        if any(not isinstance(items, list) for items in (positions, orders)) or len(orders) >= 500:
            result["status"] = "inventory_incomplete"
            return
        blocked=gate(account,positions,orders,now)
        if not clock.get("is_open"): blocked="market_closed"
        if os.getenv("INTRADAY_PAPER_ORDERS")=="1": blocked="execution_not_certified"
        result["status"]=blocked or "scanning"
        if blocked: return
        held={p["symbol"] for p in positions}|{o["symbol"] for o in orders}
        exposure=sum(abs(finite(p.get("market_value")) or 0) for p in positions)
        exposure+=sum((finite(o.get("qty")) or 0)*(finite(o.get("limit_price")) or 0)
                      for o in orders if o.get("side")=="buy")
        available=max(0,min(MAX_EXPOSURE-exposure,finite(account.get("cash")) or 0))
        remaining_slots = MAX_POSITIONS - len(positions) - sum(o.get("side") == "buy" for o in orders)
        result["starting_capacity"] = {"slots": remaining_slots, "exposure": round(available, 2),
                                       "open_positions": len(positions), "open_orders": len(orders)}
        # Data source: Alpaca IEX, 1-minute bars, session-only. Deliberately exclude
        # the current potentially incomplete bar and never infer missing bars.
        from urllib.parse import urlencode
        symbols = scan_symbols()
        result["universe_size"] = len(symbols)
        for symbol in symbols:
            if symbol in held:
                result["diagnostics"].append({"symbol":symbol,"reason":"already_held_or_pending"}); continue

            start_time=now.replace(hour=9,minute=30,second=0,microsecond=0).astimezone(timezone.utc)
            end_time=now.replace(second=0,microsecond=0).astimezone(timezone.utc)
            attempts = {}
            feed_observations = {}
            for feed in ("iex", "sip"):
                params = urlencode({"timeframe": "1Min", "start": start_time.isoformat(),
                                    "end": end_time.isoformat(), "limit": 400, "feed": feed})
                try:
                    payload = api(DATA, "/v2/stocks/" + symbol + "/bars?" + params)
                except HTTPError as exc:
                    if exc.code not in (401, 403, 429) and not 500 <= exc.code <= 599:
                        raise
                    attempts[feed] = f"feed_http_{exc.code}"
                    continue
                bars, reason = completed_session_bars(payload, start_time, end_time)
                attempts[feed] = reason
                raw_bars = payload.get("bars") if isinstance(payload, dict) else None
                if isinstance(raw_bars, list):
                    feed_observations[feed] = {"bars_returned": len(raw_bars)}
                    if raw_bars and isinstance(raw_bars[-1], dict):
                        feed_observations[feed]["latest_bar_time"] = raw_bars[-1].get("t")
                if reason == "usable":
                    break
            else:
                result["diagnostics"].append({"symbol": symbol, "reason": "no_usable_bar_feed",
                                              "bar_feed_checks": attempts,
                                              "feed_observations": feed_observations})
                continue
            opening_end = start_time + timedelta(minutes=15)
            opening_count = sum(datetime.fromisoformat(bar["t"]) < opening_end for bar in bars)
            signal, reason = evaluate(bars, opening_count=opening_count)
            result["diagnostics"].append({"symbol": symbol, "reason": reason,
                                          "bar_feed": feed, "bar_feed_checks": attempts})
            if not signal or remaining_slots <= 0: continue
            trade=plan(signal,finite(account.get("equity")),min(available, MAX_EXPOSURE / MAX_POSITIONS))
            if not trade: continue
            planned_exposure = trade["qty"] * float(trade["limit_price"])
            available = max(0, available - planned_exposure)
            remaining_slots -= 1
            result["signals"].append({"symbol": symbol, **signal, **trade, "bar_feed": feed,
                                      "planned_exposure": round(planned_exposure, 2)})
        result["remaining_capacity"] = {"slots": remaining_slots, "exposure": round(available, 2)}
        result["status"]="scanned"

    except Exception as exc:
        # Never emit credentials or raw broker errors.
        result["status"]="error";result["error_type"]=type(exc).__name__
        raise
    finally:
        OUT.parent.mkdir(parents=True,exist_ok=True)
        OUT.write_text(json.dumps(result,indent=2)+"\n")

if __name__=="__main__":
    main()
