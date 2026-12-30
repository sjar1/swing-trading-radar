"""Submit qualified Trading Radar momentum signals to Alpaca PAPER trading only.

Requires GitHub Actions secrets ALPACA_API_KEY and ALPACA_API_SECRET.
Never uses a live endpoint. No third-party packages.
"""
import json
import math
import os
import sys
from datetime import date, datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from decimal import Decimal, ROUND_FLOOR
from swing_split_stop_ledger import verify_split_stops, block_risk
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from urllib.parse import quote

import swing_events as events
from swing_risk_limit import TRADE_RISK_FRACTION

BASE = "https://paper-api.alpaca.markets"
DATA = Path("docs/data")
MAX_OPEN_POSITIONS = 12
MIN_ENTRY_SHARES = 20
MAX_REMAINING_RISK_FRACTION = Decimal("0.25")
MAX_NEW_ORDERS_PER_RUN = 2
MAX_ACCOUNT_ALLOCATION = 0.25
MAX_TRADE_RISK = float(TRADE_RISK_FRACTION)
MAX_TOTAL_OPEN_RISK = 0.125
MIN_EQUITY = 100.0
NEW_ENTRY_TARGET_MULTIPLIER = Decimal("1.5")
NEW_ENTRY_STOP_MULTIPLIER = Decimal("1.2")


def request(method, path, payload=None):
    if not path.startswith("/") or "://" in path:
        raise ValueError("Invalid Alpaca API path")
    key = os.environ["ALPACA_API_KEY"].strip()
    secret = os.environ["ALPACA_API_SECRET"].strip()
    headers = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret}
    body = None if payload is None else json.dumps(payload).encode()
    if body is not None:
        headers["Content-Type"] = "application/json"
    req = Request(BASE + path, data=body, headers=headers, method=method)
    try:
        with urlopen(req, timeout=25) as response:
            raw = response.read()
            return json.loads(raw) if raw else {}
    except HTTPError as error:
        # Never print request headers, credentials, or response bodies.
        raise RuntimeError(f"Alpaca paper API {method} {path.split('?')[0]} returned HTTP {error.code}") from None


def entry_priority(signal):
    """Prefer stronger confirmed checks, then participation and liquidity."""
    def metric(value):
        return -value if type(value) in (int, float) and math.isfinite(value) else math.inf

    return (metric(signal.get("entry_standard", {}).get("score")),
            metric(signal.get("rvol")), metric(signal.get("avg_iex_daily_dollar_volume")),
            signal["ticker"])


BUY_RESUME_AT = None


# federalreserve.gov/newsevents/pressreleases/monetary20261112a.htm
# Revised schedule. Oct 2027 is strategy only. Recheck before 2028.
CENTRAL = ZoneInfo("America/Chicago")
FED_DECISIONS = {date.fromisoformat(d) for d in (
    "2026-12-09", "2027-01-27", "2027-03-17", "2027-04-28",
    "2027-06-09", "2027-07-28", "2027-09-15", "2027-11-17", "2028-01-26")}
# Dec 30 confirmed by federalreserve.gov/newsevents/2026-december.htm.
# Future minutes are provisional three-week estimates.
FED_MINUTES = {d + timedelta(days=21) for d in FED_DECISIONS}


def fed_window(now):
    local = now.astimezone(CENTRAL)
    day = local.date()
    if day in FED_DECISIONS:
        event, hour = "decision", 14
    elif day in FED_MINUTES:
        event, hour = "minutes", 13
    elif day == date(2027, 10, 27):
        event, hour = "strategy", 14
    else:
        return None, None
    return event, local.replace(hour=hour, minute=30, second=0, microsecond=0)


def buy_resume_time(now):
    _, cutoff = fed_window(now)
    return max((t for t in (BUY_RESUME_AT, cutoff) if t and t > now), default=None)


def automatic_buys_paused(now):
    return buy_resume_time(now) is not None


def fed_entry_block(cutoff, evidence, scan, state):
    if cutoff is None:
        return None
    if state != "positive":
        return "fed_wait_for_positive_spy"
    try:
        spy = next(s for s in scan["signals"] if s["ticker"] == "SPY")
        points = evidence["entry_observations"]
        if (len(points) == 3 and datetime.fromisoformat(spy["signal_trade_at"]) >= cutoff
                and all(datetime.fromisoformat(p[field]) >= cutoff
                        for p in points for field in ("scan", "trade"))):
            return None
    except (TypeError, ValueError, KeyError, StopIteration):
        pass
    return "fed_wait_for_fresh_scans"


def ranked_entries(candidates, confirmed):
    # Preserve the original order-planning payload, even for daily scans.
    eligible = {s["ticker"]: s for s in candidates if s["ticker"] in confirmed}
    return sorted(eligible.values(), key=lambda s: entry_priority(confirmed[s["ticker"]]))


def active_equity(asset):
    return (isinstance(asset, dict) and asset.get("class") == "us_equity"
            and asset.get("status") == "active" and asset.get("tradable") is True
            and isinstance(asset.get("symbol"), str) and bool(asset["symbol"]))


def paper_asset_screen():
    checked = datetime.now(timezone.utc).isoformat()
    try:
        assets = request("GET", "/v2/assets?status=active&asset_class=us_equity")
        if not isinstance(assets, list) or not assets:
            raise ValueError("No asset directory")
        allowed = {a["symbol"] for a in assets if active_equity(a)}
    except (RuntimeError, OSError, ValueError, TypeError):
        print("Alpaca asset directory unavailable. Blocking new entries.")
        return {"checked_at": checked, "verified": False, "symbols": []}
    return {"checked_at": checked, "verified": True, "symbols": sorted(allowed)}


def paper_buy_available(ticker):
    try:
        asset = request("GET", "/v2/assets/" + quote(ticker, safe=""))
        return active_equity(asset) and asset["symbol"] == ticker
    except (RuntimeError, OSError, ValueError, TypeError):
        return False


def entry_market_state(scan, now):
    """Use only contemporaneous IEX data. Missing SPY invokes the stricter test."""
    try:
        ref = scan["swing_research_market_regime"]
        spy = next(s for s in scan["signals"] if s["ticker"] == "SPY")
        trade = datetime.fromisoformat(spy["signal_trade_at"].replace("Z", "+00:00"))
        stamp = datetime.fromisoformat(scan["generated_at"].replace("Z", "+00:00"))
        days = (now.date() - date.fromisoformat(ref["as_of"])).days
        price, close = spy["price"], ref["close"]
        if (ref["ticker"] == "SPY" and 1 <= days <= 4 and trade.date() == now.date()
                and trade <= stamp <= now and (now-trade).total_seconds() <= 300
                and all(math.isfinite(v) and v > 0 for v in (price, close))):
            return "positive" if price > close else "flat_or_down"
    except (KeyError, ValueError, TypeError, AttributeError, StopIteration):
        pass
    return "unavailable"


def market_entry_block(signal, state):
    """PAPER buys only. Preserve independent signal display and existing exits."""
    try:
        first, middle, last = [p["price"] for p in signal["entry_observations"]]
        if not all(math.isfinite(v) and v > 0 for v in (first, middle, last)):
            return "invalid_entry_prices"
        if last <= first or last < middle:
            return "three_scan_momentum_faded"
        if state != "positive":
            relative = signal["swing_context"]["vs_spy_pp"]
            if last <= middle or not math.isfinite(relative) or relative <= 0:
                return "market_requires_rising_relative_leader"
    except (KeyError, ValueError, TypeError):
        return "missing_entry_evidence"
    return None


def three_scan_confirmation(signal, generated):
    """Reject legacy confirmations, missing observations and stale or repeated trades."""
    try:
        points = signal["entry_observations"]
        if len(points) != 3 or signal.get("entry_confirmation") != "confirmed":
            return False
        scans = [datetime.fromisoformat(p["scan"]) for p in points]
        trades = [datetime.fromisoformat(p["trade"]) for p in points]
        return (scans[-1] == generated and signal["signal_trade_at"] == points[-1]["trade"]
                and signal["first_signal_trade_at"] == points[0]["trade"]
                and trades[0] < trades[1] < trades[2]
                and all(s.date() == generated.date() == t.date() and 0 <= (s-t).total_seconds() <= 300
                        for s, t in zip(scans, trades))
                and all(90 <= (b-a).total_seconds() <= 180 for a, b in zip(scans, scans[1:]))
                and all(points[i]["price"] > points[j]["ema20"] for i,j in ((1,0),(2,0),(2,1))))
    except (KeyError, TypeError, ValueError, IndexError):
        return False


def entry_cycle(ticker, evidence, history, now):
    """One stable order ID per symbol/day or verified same-day sale."""
    base = f"radar-{now:%Y%m%d}-{ticker}"
    fills = []
    for root in history:
        for item in (root, *(root.get("legs") or [])):
            if item.get("symbol") != ticker or item.get("status") != "filled":
                continue
            try:
                stamp = datetime.fromisoformat(item["filled_at"].replace("Z", "+00:00"))
                if stamp.tzinfo is None or stamp > now:
                    return None, "unverified_exit"
                stamp = stamp.astimezone(timezone.utc)
                if stamp.date() != now.date():
                    continue
                qty = float(item["filled_qty"])
                if not item.get("id") or not math.isfinite(qty) or qty <= 0:
                    return None, "unverified_exit"
                fills.append((stamp, item["side"]))
            except (KeyError, TypeError, AttributeError, ValueError):
                return None, "unverified_exit"
    exits = [stamp for stamp, side in fills if side == "sell"]
    if not exits:
        return (None, "unverified_exit") if fills else (base, None)
    last = max(exits)
    if any(stamp >= last and side != "sell" for stamp, side in fills):
        return None, "unverified_exit"
    try:
        first = datetime.fromisoformat(evidence["first_signal_trade_at"])
        second = datetime.fromisoformat(evidence["signal_trade_at"])
        if evidence.get("entry_confirmation") != "confirmed" or not last < first < second <= now:
            return None, "awaiting_post_exit_confirmation"
    except (KeyError, TypeError, ValueError):
        return None, "awaiting_post_exit_confirmation"
    return f"{base}-r{last:%H%M%S%f}", None


def reentry_clear(ticker, evidence, client_id, now):
    """Recheck the exit, open orders and position just before a repeat buy."""
    try:
        history = request("GET", "/v2/orders?status=all&limit=500&nested=true&direction=desc&symbols=" + quote(ticker))
        if not isinstance(history, list) or len(history) >= 500:
            return False
        if entry_cycle(ticker, evidence, history, now) != (client_id, None):
            return False
        pending = request("GET", "/v2/orders?status=open&limit=500&nested=false&symbols=" + quote(ticker))
        if pending != []:
            return False
        positions = request("GET", "/v2/positions")
        return isinstance(positions, list) and all(p["symbol"] != ticker for p in positions)
    except (KeyError, TypeError, AttributeError, RuntimeError, OSError, ValueError):
        return False


def fresh_signal(signal, today):
    try:
        age = (today - date.fromisoformat(signal["date"])).days
    except (ValueError, TypeError, KeyError):
        return False
    return 0 <= age <= 4


def entry_dollar_target(equity, last_equity=None):
    """Equal dollars per slot using the prior close, independent of purchase order."""
    try:
        base = float(last_equity)
    except (ValueError, TypeError, OverflowError):
        base = equity
    if not math.isfinite(base) or base <= 0:
        base = equity
    return (Decimal(str(base)) / MAX_OPEN_POSITIONS).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)


def trade_plan(signal, equity, buying_power, *, remaining_risk=None, last_equity=None):
    plan = sized_plan(signal, equity, buying_power, remaining_risk=remaining_risk, last_equity=last_equity)
    return plan if plan and plan["qty"] >= MIN_ENTRY_SHARES else None


def sized_plan(signal, equity, buying_power, *, remaining_risk=None, last_equity=None):
    price = float(signal["price"])
    stop = round(float(signal["stop_reference"]), 2)
    if not all(map(math.isfinite, (price, stop, equity, buying_power))):
        return None
    if price <= 0 or stop <= 0 or stop >= price:
        return None
    # Entry limit is a 1% price buffer. Size against the worst permitted entry.
    limit = round(price * 1.01, 2)
    if limit <= stop:
        return None
    entry = Decimal(str(limit))
    base_distance = entry - Decimal(str(stop))
    adjusted_stop = round(entry - NEW_ENTRY_STOP_MULTIPLIER * base_distance, 2)
    if adjusted_stop <= 0:
        return None
    per_share_risk = entry - adjusted_stop
    risk_budget = Decimal(str(equity)) * TRADE_RISK_FRACTION
    if remaining_risk is not None:
        if not math.isfinite(remaining_risk) or remaining_risk <= 0:
            return None
        risk_budget = min(risk_budget, Decimal(str(remaining_risk)) * MAX_REMAINING_RISK_FRACTION)
    if risk_budget < per_share_risk:
        return None
    dollars = min(entry_dollar_target(equity, last_equity),
                  Decimal(str(equity)) * Decimal(str(MAX_ACCOUNT_ALLOCATION)),
                  Decimal(str(buying_power)))
    qty = min(int(risk_budget // per_share_risk), int(dollars // entry))
    if qty < 1:
        return None
    target = float(round(entry + NEW_ENTRY_TARGET_MULTIPLIER * base_distance, 2))
    if target <= limit:
        return None
    return {"qty": qty, "limit": limit, "stop": float(adjusted_stop), "target": target,
            "risk": float(qty * per_share_risk)}


def quote_priced_add_on(signal, equity, buying_power):
    ticker = signal["ticker"]
    if not ticker.isascii() or not ticker.replace(".", "").isalpha() or len(ticker) > 8:
        return None, {"status": "invalid_symbol"}
    try:
        quote = market_data_request(f"/v2/stocks/{ticker}/quotes/latest?feed=iex")["quote"]
        timestamp = datetime.fromisoformat(quote["t"].replace("Z", "+00:00"))
        bid, ask = float(quote["bp"]), float(quote["ap"])
        signal_price = float(signal["price"])
        stop_reference = float(signal["stop_reference"])
        age = (datetime.now(timezone.utc) - timestamp).total_seconds()
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, OSError):
        return None, {"status": "quote_unavailable_or_invalid"}

    details = {"source": "alpaca_iex_latest", "timestamp": timestamp.isoformat()}
    if not 0 <= age <= 120:
        return None, {**details, "status": "quote_outside_freshness_window"}
    if not all(map(math.isfinite, (bid, ask, signal_price, stop_reference))) or not (
        0 < bid <= ask and 0 < stop_reference < min(bid, signal_price)
    ):
        return None, {**details, "status": "invalid_quote_or_stop"}
    # Keep the signal's stop distance and never raise its original stop.
    stop = min(stop_reference, ask - (signal_price - stop_reference))
    plan = trade_plan({**signal, "price": ask, "stop_reference": stop}, equity, buying_power)
    return plan, {**details, "status": "verified", "bid": bid, "ask": ask}


def current_oco_stop(parent, symbol, qty):
    """Use a nested GTC OCO only when both exits cover the remaining position."""
    if (parent.get("symbol") != symbol or parent.get("side") != "sell"
            or parent.get("type") != "limit" or parent.get("time_in_force") != "gtc"
            or parent.get("status") not in ("new", "accepted", "partially_filled")):
        return None
    legs = parent.get("legs")
    if not isinstance(legs, list) or len(legs) != 1 or not isinstance(legs[0], dict):
        return None
    leg = legs[0]
    if (leg.get("symbol") != symbol or leg.get("side") != "sell"
            or leg.get("type") not in ("stop", "stop_limit") or leg.get("time_in_force") != "gtc"
            or leg.get("status") not in ("held", "new", "accepted", "partially_filled")):
        return None
    try:
        price, target = float(leg["stop_price"]), float(parent["limit_price"])
        quantities = [(float(order["qty"]), float(order["filled_qty"])) for order in (parent, leg)]
    except (KeyError, ValueError, TypeError, OverflowError):
        return None
    if not (math.isfinite(price) and math.isfinite(target) and 0 < price < target):
        return None
    if not all(math.isfinite(total) and math.isfinite(filled) and filled >= 0
               and math.isclose(total - filled, qty, rel_tol=0, abs_tol=1e-8)
               for total, filled in quantities):
        return None
    return price


def conservative_open_risk(positions, open_orders, equity, verified_bracket_stops=None, order_history=None):
    """Reserve risk from verified open stops; unknown coverage consumes full per-trade risk budget per symbol.

    Never treat ATR recommendations as broker protection. Pending buys reserve the per-trade risk budget.
    A stop must cover the entire holding, and all data must be valid.
    This remains a planning estimate: gap/slippage losses can exceed stop risk.
    """
    verified_bracket_stops = verified_bracket_stops or {}
    budget = equity * MAX_TRADE_RISK
    expanded = [leg for order in open_orders for leg in [order, *(order.get("legs") or [])]]
    pending = {o.get("symbol") for o in expanded if o.get("side") == "buy" and o.get("symbol")}
    oco_parents = [o for o in open_orders if o.get("order_class") == "oco" and o.get("legs")]
    oco_leg_ids = {leg.get("id") for parent in oco_parents for leg in parent["legs"]
                   if isinstance(leg, dict) and leg.get("id")}
    direct_stops = [order for parent in open_orders if parent not in oco_parents
                    for order in [parent, *(parent.get("legs") or [])]
                    if order.get("id") not in oco_leg_ids and order.get("order_class") != "oco"]
    detail = []
    held = set()
    for position in positions:
        symbol = position.get("symbol")
        held.add(symbol)
        try:
            qty = float(position["qty"])
            entry = float(position["avg_entry_price"])
            market = float(position["market_value"]) / qty
            if not all(map(math.isfinite, (qty, entry, market))) or min(qty, entry, market) <= 0:
                raise ValueError("invalid position")
            if order_history is not None:
                blocks, status = verify_split_stops(position, open_orders, order_history)
                if blocks:
                    risk = block_risk(blocks, max(entry, market))
                    detail.append({"ticker": symbol, "reserved_risk": float(risk),
                                   "source": "broker_verified_split_stops"})
                    continue
                if status not in ("no_split_matches", "split_coverage_incomplete"):
                    detail.append({"ticker": symbol, "reserved_risk": budget,
                                   "source": "full_budget_reserved_unverified_stop"})
                    continue
            stops = []
            for order in direct_stops:
                if order.get("symbol") != symbol or order.get("side") != "sell":
                    continue
                if order.get("type") not in ("stop", "stop_limit") or order.get("stop_price") is None:
                    continue
                stop, covered = float(order["stop_price"]), float(order["qty"])
                if all(map(math.isfinite, (stop, covered))) and stop > 0 and covered >= qty:
                    stops.append(stop)
            bracket_stop = verified_bracket_stops.get(symbol)
            ocos = [parent for parent in oco_parents if parent.get("symbol") == symbol]
            if ocos:
                oco_stop = current_oco_stop(ocos[0], symbol, qty) if len(ocos) == 1 else None
                if oco_stop is not None and not stops and bracket_stop is None:
                    stops = [oco_stop]
                    source = "broker_verified_linked_oco_stop"
                else:
                    stops = []
                    source = "full_budget_reserved_unverified_stop"
            elif len(stops) == 0 and bracket_stop is not None:
                stops = [bracket_stop]
                source = "broker_verified_linked_held_bracket_stop"
            elif len(stops) == 1 and bracket_stop is None:
                source = "broker_visible_full_quantity_stop"
            else:
                source = "full_budget_reserved_unverified_stop"
                stops = []
            if len(stops) == 1:
                # Use the larger of entry loss and current-price downside.
                # This is deliberately conservative for winning positions.
                risk = max(0.0, qty * (max(entry, market) - stops[0]))
            else:
                risk, source = budget, "full_budget_reserved_unverified_stop"
        except (KeyError, ValueError, TypeError, ZeroDivisionError, OverflowError):
            risk, source = budget, "full_budget_reserved_invalid_data"
        detail.append({"ticker": symbol, "reserved_risk": round(risk, 2), "source": source})
    for symbol in sorted(pending if order_history is not None else pending - held):
        detail.append({"ticker": symbol, "reserved_risk": round(budget, 2),
                       "source": "pending_buy_full_budget_reservation"})
    return {"total": sum(item["reserved_risk"] for item in detail),
            "positions": detail, "budget": round(equity * MAX_TOTAL_OPEN_RISK, 2)}


def verified_current_bracket_stops(positions, open_orders, history):
    """Verify held bracket stops against current open take-profit IDs; fail closed."""
    active = {str(o.get("id")) for o in open_orders
              if o.get("id") and o.get("side") == "sell" and
              o.get("type") == "limit" and o.get("status") in ("new", "accepted")}
    result = {}
    for position in positions:
        symbol = position.get("symbol")
        try:
            qty = float(position["qty"])
            if not math.isfinite(qty) or qty <= 0:
                continue
        except (KeyError, ValueError, TypeError):
            continue
        matches = []
        for parent in history:
            if (parent.get("symbol") != symbol or parent.get("side") != "buy" or
                    parent.get("status") != "filled" or parent.get("order_class") != "bracket"):
                continue
            legs = parent.get("legs") or []
            if len(legs) != 2:
                continue
            limits = [leg for leg in legs if leg.get("side") == "sell" and
                      leg.get("type") == "limit" and leg.get("status") in ("new", "accepted")
                      and leg.get("id") and str(leg["id"]) in active]
            stops = [leg for leg in legs if leg.get("side") == "sell" and
                     leg.get("type") in ("stop", "stop_limit") and leg.get("status") == "held"]
            if len(limits) != 1 or len(stops) != 1:
                continue
            try:
                stop = float(stops[0]["stop_price"])
                valid = (float(stops[0]["qty"]) == qty and
                         float(limits[0]["qty"]) == qty and
                         math.isfinite(stop) and stop > 0)
            except (KeyError, ValueError, TypeError, OverflowError):
                valid = False
            if valid:
                matches.append(stop)
        if len(matches) == 1:
            result[symbol] = matches[0]
    return result


def bracket_stop_relationship_audit(positions, open_orders):
    """Read-only: verify held stop is a linked exit leg, never a standalone promise."""
    findings = []
    for position in positions:
        symbol = position.get("symbol")
        try:
            held_qty = float(position["qty"])
        except (KeyError, TypeError, ValueError):
            held_qty = 0
        verified = []
        ambiguous = []
        for parent in open_orders:
            legs = parent.get("legs") or []
            for leg in legs:
                if leg.get("symbol") != symbol or leg.get("side") != "sell":
                    continue
                if leg.get("type") not in ("stop", "stop_limit") or leg.get("stop_price") is None:
                    continue
                if leg.get("status") not in ("held", "new", "accepted"):
                    continue
                try:
                    qty = float(leg["qty"])
                    price = float(leg["stop_price"])
                except (KeyError, TypeError, ValueError):
                    ambiguous.append("invalid_stop_fields")
                    continue
                sibling = [x for x in legs if x is not leg and
                           x.get("symbol") == symbol and x.get("side") == "sell" and
                           x.get("type") == "limit" and x.get("status") in ("new", "accepted")]
                linked = (parent.get("order_class") == "bracket" and
                          parent.get("side") == "buy" and
                          parent.get("status") == "filled" and
                          len(sibling) == 1 and
                          leg.get("parent_order_id") == parent.get("id") and
                          sibling[0].get("parent_order_id") == parent.get("id"))
                if (linked and held_qty > 0 and qty == held_qty and
                        math.isfinite(price) and price > 0):
                    verified.append(price)
                else:
                    ambiguous.append("relationship_or_quantity_unverified")
        findings.append({
            "ticker": symbol,
            "held_bracket_stop_verified": len(verified) == 1 and not ambiguous,
            "status": ("LINKED_BRACKET_STOP_VERIFIED" if len(verified) == 1 and not ambiguous
                       else "BROKER_RELATIONSHIP_REVIEW_REQUIRED"),
            "action": "READ_ONLY",
        })
    return findings


def position_lifecycle_audit(positions, open_orders):
    """Read-only stop visibility audit; no orders are placed or canceled."""
    findings = []
    for position in positions:
        symbol = position["symbol"]
        # Alpaca nested=true may return bracket exit legs under a parent order.
        expanded = [leg for order in open_orders for leg in [order, *(order.get("legs") or [])]]
        sells = [o for o in expanded if o.get("symbol") == symbol and o.get("side") == "sell"]
        protective = [o for o in sells if o.get("type") in ("stop", "stop_limit", "trailing_stop")
                      or o.get("stop_price") is not None]
        findings.append({
            "ticker": symbol,
            "protective_sell_order_visible": bool(protective),
            "open_sell_orders": len(sells),
            "review_reason": "no_visible_protective_stop" if not protective else "none",
            "action": "review_only",
        })
    return findings


def legacy_stop_plan(position, equity, reference_stop=None):
    """Plan-only: never invent a stop or place an order for a legacy holding."""
    symbol = position["symbol"]
    qty = float(position["qty"])
    entry = float(position["avg_entry_price"])
    result = {"ticker": symbol, "action": "review_only", "order_submitted": False,
              "maximum_risk_dollars": round(equity * MAX_TRADE_RISK, 2)}
    if not math.isfinite(qty) or qty <= 0 or not math.isfinite(entry) or entry <= 0:
        return {**result, "status": "invalid_position"}
    if reference_stop is None:
        return {**result, "status": "original_stop_reference_required"}
    try:
        stop = float(reference_stop)
    except (ValueError, TypeError):
        return {**result, "status": "invalid_stop_reference"}
    if not math.isfinite(stop) or stop <= 0 or stop >= entry:
        return {**result, "status": "invalid_stop_reference"}
    entry_risk = qty * (entry - stop)
    return {**result, "status": ("within_entry_risk_budget" if entry_risk <= equity * MAX_TRADE_RISK
                                else "exceeds_entry_risk_budget"),
            "reference_stop": round(stop, 2), "entry_risk_dollars": round(entry_risk, 2),
            "quantity": qty}


def atr_stop_recommendation(position, equity, history, multiplier=2.0):
    """Advisory only: 14-day ATR stop based on latest completed daily bar."""
    import pandas as pd
    from trading_radar import indicators
    result = {"ticker": position["symbol"], "action": "review_only",
              "order_submitted": False, "method": "2x_ATR14"}
    if history is None or len(history) < 65:
        return {**result, "status": "insufficient_market_history"}
    try:
        bars = indicators(history)
        latest = bars.iloc[-1]
        price = float(latest["Close"])
        atr = float(latest["atr"])
        qty = float(position["qty"])
        entry = float(position["avg_entry_price"])
        if not all(map(math.isfinite, (price, atr, qty, entry, equity))) or min(price, atr, qty, entry, equity) <= 0:
            return {**result, "status": "invalid_market_data"}
        stop = round(price - multiplier * atr, 2)
        if stop <= 0 or stop >= price:
            return {**result, "status": "invalid_stop_price"}
        # Entry-based budget is an accounting check, not a guaranteed maximum loss.
        entry_risk = max(0.0, qty * (entry - stop))
        current_downside = qty * (price - stop)
        budget = equity * MAX_TRADE_RISK
        return {**result, "status": "within_entry_risk_budget" if entry_risk <= budget else "exceeds_entry_risk_budget",
                "reference_price": round(price, 2), "atr14": round(atr, 4),
                "suggested_stop": stop, "quantity": qty,
                "entry_risk_dollars": round(entry_risk, 2),
                "current_price_to_stop_dollars": round(current_downside, 2),
                "maximum_entry_risk_dollars": round(budget, 2),
                "note": "Stop orders can slip; The risk cap is a planning threshold, not guaranteed loss protection"}
    except (ValueError, TypeError, KeyError, IndexError, OverflowError):
        return {**result, "status": "invalid_market_data"}


def build_atr_stop_recommendations(positions, equity):
    """Download daily price history for held tickers; fail safely on data gaps."""
    import yfinance as yf
    recommendations = []
    for position in positions:
        symbol = position["symbol"]
        try:
            history = yf.download(symbol, period="6mo", interval="1d",
                                  auto_adjust=True, progress=False, timeout=12)
            if hasattr(history.columns, "nlevels") and history.columns.nlevels > 1:
                history.columns = history.columns.get_level_values(0)
            # Avoid a possibly incomplete session candle: use completed bars only.
            if not history.empty:
                from zoneinfo import ZoneInfo
                market_date = datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York")).date()
                history = history[history.index.date < market_date]
            item = atr_stop_recommendation(position, equity, history)
        except Exception:
            item = {"ticker": symbol, "action": "review_only", "order_submitted": False,
                    "method": "2x_ATR14", "status": "market_data_unavailable"}
        recommendations.append(item)
    return recommendations


def protective_order_dry_run(positions, open_orders, recommendations):
    """Reconcile candidate stops; never call the broker or submit/cancel orders."""
    plans = []
    by_symbol = {item["ticker"]: item for item in recommendations}
    for position in positions:
        symbol = position["symbol"]
        base = {"ticker": symbol, "mode": "DRY_RUN_ONLY",
                "order_submitted": False, "order_canceled": False}
        # Treat every visible sell order as a conflict, including bracket legs.
        # Missing broker orders are not proof that no hidden/conditional orders exist.
        related = []
        for order in open_orders:
            related.extend([order, *(order.get("legs") or [])])
        sells = [order for order in related
                 if order.get("symbol") == symbol and order.get("side") == "sell"]
        if sells:
            plans.append({**base, "status": "existing_sell_order_review_required",
                          "visible_sell_orders": len(sells)})
            continue
        rec = by_symbol.get(symbol)
        if not rec or rec.get("status") != "within_entry_risk_budget":
            plans.append({**base, "status": "risk_or_market_data_review_required",
                          "reason": rec.get("status", "missing_recommendation") if rec else "missing_recommendation"})
            continue
        try:
            qty = float(position["qty"])
            stop = float(rec["suggested_stop"])
            price = float(rec["reference_price"])
            if not all(map(math.isfinite, (qty, stop, price))) or qty <= 0 or qty != int(qty) or not 0 < stop < price:
                raise ValueError("Invalid order parameters")
            plans.append({**base, "status": "candidate_requires_manual_approval",
                          "proposed_order": {"symbol": symbol, "side": "sell",
                              "type": "stop", "time_in_force": "gtc",
                              "qty": str(int(qty)), "stop_price": str(stop)},
                          "note": "Unsubmitted proposal; broker order history and live quotes not fully reconciled"})
        except (ValueError, TypeError, KeyError, OverflowError):
            plans.append({**base, "status": "invalid_order_parameters"})
    return plans


def intraday_slot_reservation(audit_path=None, now=None):
    """Release reservation only on a recent independent PAPER account identity audit."""
    path = audit_path or DATA / "account_risk_audit.json"
    now = now or datetime.now(timezone.utc)
    base = {"reserved_slots": 2, "account_separation_verified": False,
            "reason": "account_separation_unverified"}
    try:
        report = json.loads(Path(path).read_text())
        timestamp = datetime.fromisoformat(report["generated_at"].replace("Z", "+00:00"))
        age = (now - timestamp).total_seconds()
        if timestamp.tzinfo is None or age < 0 or age > 36 * 3600:
            return {**base, "reason": "account_audit_stale"}
        if report.get("mode") != "PAPER_READ_ONLY" or report.get("status") != "verified_read_only":
            return {**base, "reason": "account_audit_not_verified"}
        if report.get("account_relationship") != "separate":
            return {**base, "reason": "accounts_shared_or_unverified"}
        return {"reserved_slots": 0, "account_separation_verified": True,
                "reason": "fresh_separate_paper_accounts_verified"}
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return {**base, "reason": "account_audit_unavailable"}


def protective_coverage_report(positions, open_orders, recommendations, equity):
    """Read-only portfolio coverage and risk eligibility; never authorizes orders."""
    by_symbol = {r.get("ticker"): r for r in recommendations}
    result = []
    for p in positions:
        symbol = p.get("symbol")
        related = [o for parent in open_orders for o in [parent, *(parent.get("legs") or [])]
                   if o.get("symbol") == symbol and o.get("side") == "sell"]
        protective = [o for o in related if o.get("type") in ("stop", "stop_limit", "trailing_stop")
                      or o.get("stop_price") is not None]
        rec = by_symbol.get(symbol, {})
        row = {"ticker": symbol, "mode": "READ_ONLY", "order_submitted": False,
               "protective_order_visible": bool(protective),
               "sell_order_conflict": bool(related),
               "suggested_stop": rec.get("suggested_stop"),
               "entry_risk_dollars": rec.get("entry_risk_dollars"),
               "risk_budget_dollars": round(equity * MAX_TRADE_RISK, 2)}
        if protective:
            row["status"] = "protected_visible"
        elif related:
            row["status"] = "sell_order_requires_review"
        elif rec.get("status") == "within_entry_risk_budget":
            row["status"] = "eligible_for_broker_reconciliation_and_explicit_approval"
        else:
            row["status"] = "blocked_risk_or_data"
            row["reason"] = rec.get("status", "missing_recommendation")
        result.append(row)
    return result


def ford_execution_readiness(positions, open_orders, dry_run_plans, account_status, market_open):
    """Readiness gate only. No broker writes; no live execution switch."""
    result = {"ticker": "F", "mode": "PAPER_PREPARATION_ONLY",
              "order_submitted": False, "execution_enabled": False}
    if account_status != "ACTIVE" or not market_open:
        return {**result, "status": "account_or_market_not_ready"}
    matches = [p for p in positions if p.get("symbol") == "F"]
    if len(matches) != 1:
        return {**result, "status": "position_missing_or_ambiguous"}
    p = matches[0]
    candidate = next((x for x in dry_run_plans if x.get("ticker") == "F"), None)
    if not candidate or candidate.get("status") != "candidate_requires_manual_approval":
        return {**result, "status": "no_approved_candidate"}
    order = candidate.get("proposed_order", {})
    try:
        qty = float(p["qty"])
        expected = float(order["qty"])
        stop = float(order["stop_price"])
        if not all(map(math.isfinite, (qty, expected, stop))) or qty <= 0 or qty != int(qty) or qty != expected or stop <= 0:
            return {**result, "status": "quantity_or_stop_invalid"}
    except (KeyError, TypeError, ValueError, OverflowError):
        return {**result, "status": "quantity_or_stop_invalid"}
    # Do not assume the open-orders endpoint exhaustively covers broker history.
    for parent in open_orders:
        for item in [parent, *(parent.get("legs") or [])]:
            if item.get("symbol") == "F" and item.get("side") == "sell":
                return {**result, "status": "sell_order_conflict"}
    return {**result, "status": "preliminary_checks_passed",
            "quantity": int(qty), "stop_price": round(stop, 2),
            "remaining_gates": ["full_order_history", "fresh_broker_quote",
                                "broker_position_recheck", "idempotent_client_order_id",
                                "explicit_execution_enablement"]}


def market_data_request(path):
    """Read-only Alpaca IEX data request; never sends orders."""
    if not path.startswith("/v2/stocks/") or "://" in path:
        raise ValueError("Invalid Alpaca market-data path")
    key = os.environ["ALPACA_API_KEY"].strip()
    secret = os.environ["ALPACA_API_SECRET"].strip()
    req = Request("https://data.alpaca.markets" + path,
                  headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
                  method="GET")
    try:
        with urlopen(req, timeout=25) as response:
            return json.loads(response.read())
    except HTTPError as error:
        raise RuntimeError(f"Alpaca market data returned HTTP {error.code}") from None


def ford_broker_reconciliation(readiness, expected_position, now=None):
    """Read-only broker checks. Fail closed on incomplete history or stale quotes."""
    from datetime import timedelta
    supplied_now = now is not None
    now = now or datetime.now(timezone.utc)
    base = {"ticker": "F", "mode": "PAPER_PREPARATION_ONLY",
            "execution_enabled": False, "order_submitted": False}
    if readiness.get("status") != "preliminary_checks_passed":
        return {**base, "status": "preliminary_checks_not_passed"}
    stage = "order_history"
    try:
        # Traverse descending order history using Alpaca's until cursor.
        # Fail closed if pages repeat, timestamps are missing, or the cap is hit.
        history = []
        seen_ids = set()
        until = None
        for page_index in range(30):
            path = "/v2/orders?status=all&limit=500&nested=true&direction=desc"
            if until:
                path += "&until=" + quote_path(until)
            page = request("GET", path)
            if not isinstance(page, list) or len(page) > 500:
                return {**base, "status": "order_history_incomplete"}
            if not page:
                break
            ids = [order.get("id") for order in page]
            if any(not order_id or order_id in seen_ids for order_id in ids) or len(set(ids)) != len(ids):
                return {**base, "status": "order_history_pagination_ambiguous"}
            seen_ids.update(ids)
            history.extend(page)
            if len(page) < 500:
                break
            last = page[-1].get("created_at")
            if not last or (until is not None and last >= until):
                return {**base, "status": "order_history_pagination_ambiguous"}
            until = last
        else:
            return {**base, "status": "order_history_page_limit_reached"}
        for parent in history:
            for order in [parent, *(parent.get("legs") or [])]:
                if order.get("symbol") != "F" or order.get("side") != "sell":
                    continue
                if order.get("status") in ("new", "accepted", "pending_new", "partially_filled",
                                           "held", "stopped", "suspended", "accepted_for_bidding",
                                           "pending_replace", "pending_cancel", "calculated"):
                    return {**base, "status": "historical_sell_order_conflict"}
        stage = "position_recheck"
        current = request("GET", "/v2/positions/F")
        original_qty = float(expected_position["qty"])
        current_qty = float(current["qty"])
        if not math.isfinite(current_qty) or current_qty <= 0 or current_qty != original_qty:
            return {**base, "status": "broker_position_changed"}
        stage = "latest_quote"
        # Market-data quotes are served from data.alpaca.markets, not the
        # paper trading endpoint. Keep credentials scoped to Alpaca hosts.
        quote = market_data_request("/v2/stocks/F/quotes/latest?feed=iex")
        item = quote.get("quote") or {}
        timestamp = datetime.fromisoformat(item["t"].replace("Z", "+00:00"))
        bid = float(item["bp"])
        ask = float(item["ap"])
        stop = float(readiness["stop_price"])
        if timestamp.tzinfo is None:
            return {**base, "status": "quote_timestamp_invalid"}
        quote_age_seconds = round(((now if supplied_now else datetime.now(timezone.utc)) - timestamp).total_seconds(), 1)
        if quote_age_seconds < 0:
            return {**base, "status": "quote_timestamp_in_future",
                    "quote_age_seconds": quote_age_seconds,
                    "quote_timestamp": timestamp.isoformat()}
        if quote_age_seconds > 120:
            return {**base, "status": "quote_stale",
                    "quote_age_seconds": quote_age_seconds,
                    "quote_timestamp": timestamp.isoformat(),
                    "quote_source": "alpaca_iex_latest",
                    "quote_freshness_limit_seconds": 120}
        if not all(map(math.isfinite, (bid, ask, stop))) or not 0 < bid <= ask or not 0 < stop < bid:
            return {**base, "status": "quote_or_stop_invalid"}
        stage = "duplicate_order_id"
        client_id = "radar-protect-f-" + now.strftime("%Y%m%d")
        try:
            existing = request("GET", "/v2/orders:by_client_order_id?client_order_id=" + quote_path(client_id))
            if existing:
                return {**base, "status": "duplicate_client_order_id"}
        except RuntimeError as error:
            if "HTTP 404" not in str(error):
                raise
        return {**base, "status": "broker_checks_passed_read_only",
                "verified_quantity": int(current_qty), "stop_price": stop,
                "quote_bid": bid, "quote_ask": ask, "quote_timestamp": timestamp.isoformat(),
                "quote_age_seconds": quote_age_seconds, "quote_source": "alpaca_iex_latest",
                "proposed_client_order_id": client_id,
                "history_orders_checked": len(history),
                "remaining_gates": ["explicit_execution_enablement"]}
    except (KeyError, TypeError, ValueError, OverflowError, RuntimeError, URLError) as error:
        return {**base, "status": "broker_reconciliation_unavailable",
                "failed_stage": stage, "failure_type": type(error).__name__}


def submit_authorized_ford_paper_stop(readiness, reconciliation):
    """One explicitly authorized PAPER stop; revalidate immediately before POST."""
    base = {"ticker": "F", "execution_enabled": True, "order_submitted": False}
    if os.getenv("FORD_PAPER_STOP_AUTHORIZED") != "YES_14_SHARES_AT_11_62":
        return {**base, "execution_enabled": False, "status": "authorization_not_enabled"}
    if BASE != "https://paper-api.alpaca.markets":
        return {**base, "status": "non_paper_endpoint_blocked"}
    if readiness.get("status") != "preliminary_checks_passed" or reconciliation.get("status") != "broker_checks_passed_read_only":
        return {**base, "status": "reconciliation_not_passed"}
    if readiness.get("quantity") != 14 or float(readiness.get("stop_price", 0)) != 11.62:
        return {**base, "status": "authorization_terms_mismatch"}
    # Never trust an earlier quote, position or order-history snapshot.
    try:
        clock = request("GET", "/v2/clock")
        account = request("GET", "/v2/account")
        if not clock.get("is_open") or account.get("status") != "ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"):
            return {**base, "status": "account_or_market_not_ready"}
        fresh = ford_broker_reconciliation(readiness, {"qty": "14"})
        if fresh.get("status") != "broker_checks_passed_read_only" or fresh.get("verified_quantity") != 14:
            return {**base, "status": "final_reconciliation_failed", "final_check": fresh.get("status")}
        client_id = fresh["proposed_client_order_id"]
        # Recheck open orders at the last possible moment.
        open_orders = request("GET", "/v2/orders?status=open&limit=500&nested=true")
        if not isinstance(open_orders, list) or len(open_orders) >= 500:
            return {**base, "status": "open_orders_incomplete"}
        for parent in open_orders:
            for order in [parent, *(parent.get("legs") or [])]:
                if order.get("symbol") == "F" and order.get("side") == "sell":
                    return {**base, "status": "existing_sell_order_conflict"}
        payload = {"symbol": "F", "qty": "14", "side": "sell", "type": "stop",
                   "time_in_force": "gtc", "stop_price": "11.62",
                   "client_order_id": client_id}
        submitted = request("POST", "/v2/orders", payload)
        return {**base, "status": "submitted_to_alpaca_paper",
                "order_submitted": True, "order_id": submitted.get("id"),
                "client_order_id": client_id, "quantity": 14, "stop_price": 11.62}
    except (RuntimeError, URLError, ValueError, KeyError, TypeError) as error:
        # Network errors after POST are ambiguous: do not retry automatically.
        return {**base, "status": "submission_or_verification_uncertain",
                "failure_type": type(error).__name__, "manual_reconciliation_required": True}


def ford_protective_order_status(submission):
    """Read broker order state for dashboard; never submit or modify orders."""
    base = {"ticker": "F", "source": "alpaca_paper", "status": "unavailable"}
    client_id = "radar-protect-f-20261130"
    if submission.get("client_order_id"):
        client_id = submission["client_order_id"]
    try:
        order = request("GET", "/v2/orders:by_client_order_id?client_order_id=" + quote_path(client_id))
        if not isinstance(order, dict) or order.get("symbol") != "F" or order.get("side") != "sell":
            return {**base, "status": "unexpected_broker_response"}
        return {**base, "status": str(order.get("status") or "unknown"),
                "order_id": order.get("id"), "client_order_id": client_id,
                "quantity": order.get("qty"), "filled_quantity": order.get("filled_qty"),
                "stop_price": order.get("stop_price"), "submitted_at": order.get("submitted_at"),
                "filled_at": order.get("filled_at"), "canceled_at": order.get("canceled_at"),
                "rejected_at": order.get("failed_at"), "checked_at": datetime.now(timezone.utc).isoformat()}
    except RuntimeError as error:
        if "HTTP 404" in str(error):
            return {**base, "status": "not_found", "client_order_id": client_id}
        return {**base, "status": "broker_lookup_failed"}
    except (URLError, KeyError, ValueError, TypeError):
        return {**base, "status": "broker_lookup_failed"}


def quote_path(value):
    return quote(value, safe="")


def reconcile_entry_metadata(positions, submitted_orders):
    """Read-only metadata ledger; never assume a submitted order was filled."""
    path = DATA / "entry_metadata.json"
    try:
        existing = json.loads(path.read_text())
        records = existing.get("entries", {}) if isinstance(existing, dict) else {}
        if not isinstance(records, dict):
            records = {}
    except (OSError, ValueError, TypeError):
        records = {}
    for item in submitted_orders:
        ticker = item["ticker"]
        records[ticker] = {
            "ticker": ticker, "client_order_id": item["client_order_id"],
            "broker_order_id": item.get("id"),
            "planned_limit": item["limit"], "original_stop": item["stop"],
            "original_3r_target": item["target"], "planned_shares": item["qty"],
            "submitted_at": item["submitted_at"], "entry_filled_at": None,
            "entry_price_verified": None, "status": "submitted_unverified"
        }
    held = {p["symbol"]: p for p in positions}
    for ticker, item in records.items():
        client_id = item.get("client_order_id")
        if not client_id:
            continue
        try:
            order = request("GET", "/v2/orders:by_client_order_id?client_order_id=" + quote_path(client_id))
            if not isinstance(order, dict) or order.get("symbol") != ticker or order.get("side") != "buy":
                item["status"] = "broker_identity_mismatch"
                continue
            item["status"] = str(order.get("status") or "unknown")
            if item["status"] == "filled" and order.get("filled_at") and ticker in held:
                item["entry_filled_at"] = order["filled_at"]
                try:
                    item["entry_price_verified"] = float(order["filled_avg_price"])
                except (ValueError, TypeError, KeyError):
                    item["entry_price_verified"] = None
            elif item["status"] != "filled":
                item["entry_filled_at"] = None
                item["entry_price_verified"] = None
        except (RuntimeError, URLError, ValueError, TypeError):
            item["status"] = "broker_lookup_unavailable"
    DATA.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"generated_at": datetime.now(timezone.utc).isoformat(),
                                "mode": "PAPER_READ_ONLY_METADATA", "entries": records}, indent=2) + "\n")
    return records


def manual_signal_sizes(signals, screen, equity, cash_limit, remaining_risk, last_equity):
    """Independent PAPER estimates for display only, including held and unconfirmed names."""
    if screen.get("verified") is not True:
        return {}
    allowed = set(screen.get("symbols", []))
    sizes = {}
    for signal in signals:
        try:
            symbol = signal["ticker"]
            standard = signal["entry_standard"]
            if (symbol not in allowed or signal.get("qualified") is not True
                    or standard.get("version") != 2 or standard.get("passed") is not True
                    or signal["filter_checks"].get("liquidity_10d") is not True
                    or not signal["avg_iex_daily_dollar_volume_10d"] >= 3_000_000):
                continue
            plan = trade_plan(signal, equity, cash_limit, remaining_risk=remaining_risk,
                              last_equity=last_equity)
            if plan:
                sizes[symbol] = plan
        except (AttributeError, KeyError, TypeError, ValueError, ArithmeticError):
            continue
    return sizes


def main():
    if os.getenv("ALPACA_API_KEY") is None or os.getenv("ALPACA_API_SECRET") is None:
        raise RuntimeError("Alpaca paper credentials are missing; no orders submitted")
    intraday = os.getenv("RADAR_INTRADAY") == "1"
    if intraday:
        from zoneinfo import ZoneInfo
        local = datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York"))
        minute = local.hour * 60 + local.minute
        if local.weekday() >= 5 or not 9*60+45 <= minute < 15*60+45:
            print("Outside intraday trading window; no paper orders")
            return
        clock = request("GET", "/v2/clock")
        if not clock.get("is_open"):
            print("Alpaca market clock closed; no paper orders")
            return
    payload = json.loads((DATA / ("intraday_signals.json" if intraday else "signals.json")).read_text())
    generated = datetime.fromisoformat(payload["generated_at"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    if generated.tzinfo is None or abs((now - generated).total_seconds()) > (20 * 60 if intraday else 36 * 3600):
        raise RuntimeError("Scanner output is stale; no orders submitted")
    account = request("GET", "/v2/account")
    if account.get("status") != "ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"):
        raise RuntimeError("Paper account is not active or is blocked")
    equity = float(account["equity"])
    last_equity = account.get("last_equity")
    cash = max(0.0, float(account["cash"]))
    buying_power = max(0.0, min(float(account["buying_power"]), cash))
    if equity < MIN_EQUITY:
        raise RuntimeError("Paper account equity below safety minimum")
    positions = request("GET", "/v2/positions")
    open_orders = request("GET", "/v2/orders?status=open&limit=500&nested=true")
    held = {p["symbol"] for p in positions}
    # Only entry-side orders reserve a new position slot; bracket exit legs
    # are protective orders attached to positions already counted in held.
    pending = {o["symbol"] for o in open_orders if o.get("side") == "buy"}
    used = held | pending
    lifecycle_audit = position_lifecycle_audit(positions, open_orders)
    bracket_relationship_audit = bracket_stop_relationship_audit(positions, open_orders)
    legacy_stop_plans = [legacy_stop_plan(p, equity) for p in positions]
    atr_stop_recommendations = build_atr_stop_recommendations(positions, equity)
    protective_stop_dry_run = protective_order_dry_run(positions, open_orders, atr_stop_recommendations)
    coverage = protective_coverage_report(positions, open_orders, atr_stop_recommendations, equity)
    # Release the legacy reservation only with a fresh independent broker
    # identity audit. Fail closed to two reserved slots if evidence expires.
    slot_audit = intraday_slot_reservation(now=now)
    intraday_reserved_slots = slot_audit["reserved_slots"]
    effective_max_positions = max(0, MAX_OPEN_POSITIONS - intraday_reserved_slots)
    # Read-only broker history is required for held bracket verification.
    # Any API failure aborts before submitting new PAPER buys.
    order_history = request("GET", "/v2/orders?status=all&limit=500&nested=true&direction=desc")
    verified_bracket_stops = verified_current_bracket_stops(positions, open_orders, order_history)
    risk_ledger = conservative_open_risk(positions, open_orders, equity, verified_bracket_stops, order_history)
    existing_risk = risk_ledger["total"]
    unverified_protection = any(item["source"] not in ("broker_visible_full_quantity_stop", "broker_verified_linked_held_bracket_stop", "broker_verified_linked_oco_stop", "broker_verified_split_stops")
                                for item in risk_ledger["positions"])
    # Unknown stops and pending buys reserve a full per-trade risk budget each; this estimate
    # does not substitute for broker reconciliation or guarantee stop fills.
    # Daily scheduled scans may occur after the closing bell. Never queue stale
    # day orders outside regular market hours; still publish the account snapshot.
    market_open = bool(request("GET", "/v2/clock").get("is_open"))
    ford_readiness = ford_execution_readiness(positions, open_orders, protective_stop_dry_run, account.get("status"), market_open)
    ford_broker_checks = ford_broker_reconciliation(ford_readiness, next((p for p in positions if p.get("symbol") == "F"), {})) if ford_readiness.get("status") == "preliminary_checks_passed" else {"ticker": "F", "status": "preliminary_checks_not_passed", "execution_enabled": False, "order_submitted": False}
    ford_stop_submission = submit_authorized_ford_paper_stop(ford_readiness, ford_broker_checks) if not intraday else {"ticker": "F", "status": "intraday_execution_excluded", "order_submitted": False}
    if not market_open:
        print("Market closed: account snapshot only; no new PAPER orders")
    # Both automatic entry paths need a recent three-scan intraday confirmation.
    try:
        confirmation = payload if intraday else json.loads((DATA / "intraday_signals.json").read_text())
        confirmation_at = datetime.fromisoformat(confirmation["generated_at"].replace("Z", "+00:00"))
        confirmed = {s["ticker"]: s for s in confirmation["signals"]
                     if s.get("qualified") is True and three_scan_confirmation(s, confirmation_at)
                     and s.get("entry_standard", {}).get("version") == 2
                     and s.get("filter_checks", {}).get("liquidity_10d") is True
                     and s.get("avg_iex_daily_dollar_volume_10d", 0) >= 3_000_000
                     and s["entry_standard"].get("passed") is True
                     and s.get("date") == now.date().isoformat()} if (
            confirmation.get("mode") == "intraday_iex" and confirmation_at.tzinfo is not None
            and 0 <= (now - confirmation_at).total_seconds() <= 180
        ) else {}
    except (OSError, AttributeError, KeyError, TypeError, ValueError):
        confirmed = {}
    candidates = [s for s in payload.get("signals", []) if market_open
                  if s.get("qualified") is True and s.get("strategy") in ("momentum", "momentum_pullback")
                  and fresh_signal(s, now.date())]
    asset_screen = paper_asset_screen()
    candidates = [s for s in candidates if s.get("ticker") in asset_screen["symbols"]]
    awaiting_confirmation = {s["ticker"] for s in candidates if s.get("ticker") not in confirmed}
    candidates = ranked_entries(candidates, confirmed)
    fed_event, fed_cutoff = fed_window(now)
    labels, cutoff = events.calendar(now)
    resume = max((t for t in (buy_resume_time(now), cutoff) if t and t > now), default=None)
    guard = confirmation.get("market_guard", {}) if confirmed else (payload.get("market_guard", {}) if intraday else {})
    paused = resume is not None
    pause_reason = "fed_release_pause" if fed_cutoff and now < fed_cutoff else "automatic_buys_paused"
    if cutoff and now < cutoff and not (fed_cutoff and now < fed_cutoff):
        pause_reason = "economic_release_pause"
    new_orders = []
    diagnostics = {
        "economic_events": labels, "economic_cutoff": cutoff.isoformat() if cutoff else None,
        "market_guard": guard, "blocked_study": [],
        "market_open": market_open,
        "minimum_entry_shares": MIN_ENTRY_SHARES,
        "entry_target_dollars": float(entry_dollar_target(equity, last_equity)),
        "signals_seen": len(payload.get("signals", [])),
        "qualified_momentum_signals": len(candidates),
        "awaiting_entry_confirmation": sorted(awaiting_confirmation),
        "momentum_rejection_counts": payload.get("momentum_rejection_counts", {}),
        "pullback_rejection_counts": payload.get("pullback_rejection_counts", {}),
        "qualified_strategy_counts": payload.get("qualified_strategy_counts", {}),
        "occupied_position_slots": len(used),
        "open_risk_ledger": risk_ledger,
        "unverified_risk_coverage": unverified_protection,
        "available_risk_budget": round(max(0, equity * MAX_TOTAL_OPEN_RISK - existing_risk), 2),
        "maximum_position_slots": MAX_OPEN_POSITIONS,
        "swing_position_capacity": effective_max_positions,
        "intraday_reserved_slots": intraday_reserved_slots,
        "account_separation_audit": slot_audit,
        "buy_pause_until": resume.isoformat() if paused else None,
        "fed_event": fed_event,
        "fed_cutoff": fed_cutoff.isoformat() if fed_cutoff else None,
        "execution_reason": (
            pause_reason if paused else
            "market_closed" if not market_open else
            "position_capacity_reached" if len(used) >= effective_max_positions else
            "awaiting_second_qualifying_scan" if not candidates and awaiting_confirmation else
            "no_qualified_momentum_signals" if not candidates else
            "evaluating_candidates"
        ),
    }
    # Publish per-candidate decision reasons without exposing broker identifiers.
    diagnostics["candidate_decisions"] = []
    for rank, signal in enumerate(candidates, 1):
        ticker = signal.get("ticker", "")
        evidence = confirmed[ticker]
        if paused:
            reason = pause_reason
        elif ticker in used:
            reason = "existing_position_or_pending_entry"
        elif len(used) >= effective_max_positions:
            reason = "position_capacity_reached"
        elif unverified_protection:
            reason = "unverified_existing_position_risk"
        elif equity * MAX_TOTAL_OPEN_RISK - existing_risk <= 0:
            reason = "aggregate_risk_budget_exhausted"
        else:
            reason = "eligible_for_order_planning"
        diagnostics["candidate_decisions"].append({
            "priority_rank": rank, "entry_score": evidence["entry_standard"].get("score"),
            "projected_rvol": evidence.get("rvol"), "avg_iex_daily_dollar_volume": evidence.get("avg_iex_daily_dollar_volume"),
            "ticker": ticker, "signal_qualified": True, "held_at_scan": ticker in held,
            "execution_status": "BLOCKED" if reason != "eligible_for_order_planning" else "PENDING_PREFLIGHT",
            "reason": reason,
        })
    market_state = entry_market_state(confirmation, now) if confirmed else "unavailable"
    diagnostics["entry_market_state"] = market_state
    decisions_by_ticker = {decision["ticker"]: decision for decision in diagnostics["candidate_decisions"]}
    for signal in candidates:
        ticker = signal.get("ticker", "")
        from swing_universe_limits import valid_symbol
        if not valid_symbol(ticker):
            continue
        decision = decisions_by_ticker[ticker]
        if ticker in used:
            continue
        if len(new_orders) >= MAX_NEW_ORDERS_PER_RUN or len(used) >= effective_max_positions:
            decision.update(execution_status="BLOCKED", reason=(
                "order_limit_reached" if len(new_orders) >= MAX_NEW_ORDERS_PER_RUN else "position_capacity_reached"))
            continue
        if unverified_protection:
            diagnostics["execution_reason"] = "unverified_existing_position_risk"
            break
        remaining_risk = equity * MAX_TOTAL_OPEN_RISK - existing_risk
        if remaining_risk <= 0:
            diagnostics["execution_reason"] = "aggregate_risk_budget_exhausted"
            break
        decision["entry_risk_ceiling"] = float((Decimal(str(remaining_risk)) * MAX_REMAINING_RISK_FRACTION).quantize(Decimal("0.01"), rounding=ROUND_FLOOR))
        full_plan = sized_plan(signal, equity, buying_power, last_equity=last_equity)
        plan = trade_plan(signal, equity, buying_power, remaining_risk=remaining_risk, last_equity=last_equity)
        if plan is None:
            sized = sized_plan(signal, equity, buying_power, remaining_risk=remaining_risk, last_equity=last_equity)
            decision.update(execution_status="BLOCKED",
                            reason="below_minimum_shares" if full_plan else "invalid_or_unaffordable_trade_plan",
                            affordable_shares=sized["qty"] if sized else 0,
                            minimum_shares=MIN_ENTRY_SHARES)
            continue
        evidence = confirmed[ticker]
        state = market_state if guard.get("mode") == "healthy" else "unavailable"
        block = (pause_reason if paused else
                 events.restriction(guard, ticker, evidence, cutoff, len(new_orders))
                 or fed_entry_block(fed_cutoff, evidence, confirmation, market_state)
                 or market_entry_block(evidence, state))
        if not block and guard.get("mode") != "healthy":
            reduced = events.reduced_plan(plan, MIN_ENTRY_SHARES)
            if reduced is None:
                block = "uncertain_below_minimum"
            else:
                plan = reduced
        if block:
            decision.update(execution_status="BLOCKED", reason=block)
            diagnostics["blocked_study"].append(dict(ticker=ticker, reason=block,
                limit=plan["limit"], stop=plan["stop"], qty=plan["qty"]))
            continue
        decision.update(planned_dollars=round(plan["qty"] * plan["limit"], 2), planned_shares=plan["qty"], standard_shares=full_plan["qty"],
                        planned_risk=plan["risk"], portfolio_risk_available=round(remaining_risk, 2),
                        downsized_for_portfolio_risk=plan["qty"] < full_plan["qty"])
        if paused:  # Keep a separate hard interlock before any broker entry.
            break
        client_id, block = entry_cycle(ticker, confirmed[ticker], order_history, now)
        if block:
            decision.update(execution_status="BLOCKED", reason=block)
            continue
        decision["same_day_reentry"] = "-r" in client_id
        order = {
            "symbol": ticker, "qty": str(plan["qty"]), "side": "buy",
            "type": "limit", "time_in_force": "gtc",
            "limit_price": str(plan["limit"]),
            "order_class": "bracket",
            "take_profit": {"limit_price": str(plan["target"])},
            "stop_loss": {"stop_price": str(plan["stop"])},
            "client_order_id": client_id,
        }
        # Alpaca rejects reused client IDs, including already filled orders.
        try:
            prior = request("GET", "/v2/orders:by_client_order_id?client_order_id=" + quote(client_id))
            if prior:
                print(f"Skipping {ticker}: client order ID already exists")
                # Historical closed orders block reuse of this ID but occupy no slot.
                if prior.get("status") not in {"filled", "canceled", "expired", "rejected"}:
                    used.add(ticker)
                decision.update(execution_status="BLOCKED", reason="existing_client_order")
                continue
        except RuntimeError as error:
            if "HTTP 404" not in str(error):
                raise
        if not paper_buy_available(ticker):
            decision.update(execution_status="BLOCKED", reason="alpaca_tradability_unverified")
            asset_screen["symbols"] = [s for s in asset_screen["symbols"] if s != ticker]
            continue
        if decision["same_day_reentry"] and not reentry_clear(
                ticker, confirmed[ticker], client_id, datetime.now(timezone.utc)):
            decision.update(execution_status="BLOCKED", reason="reentry_not_clear")
            continue
        submitted = request("POST", "/v2/orders", order)
        decision.update(execution_status="SUBMITTED", reason="paper_bracket_submitted")
        new_orders.append({"ticker": ticker, "id": submitted.get("id"), "client_order_id": client_id, "submitted_at": now.isoformat(), "qty": plan["qty"],
                           "limit": plan["limit"], "stop": plan["stop"], "target": plan["target"]})
        used.add(ticker)
        pending.add(ticker)
        buying_power -= plan["qty"] * plan["limit"]
        existing_risk += plan["risk"]
        print(f"Submitted PAPER bracket limit order for {ticker}: {plan['qty']} shares")
    ford_order_status = ford_protective_order_status(ford_stop_submission) if not intraday else {"ticker": "F", "status": "not_checked_intraday"}
    # Read-only account snapshot for the public dashboard. Avoid credentials and personal identifiers.
    account_after = request("GET", "/v2/account")
    positions_after = request("GET", "/v2/positions")
    entry_metadata = reconcile_entry_metadata(positions_after, new_orders)
    filled_sells = {}
    for root_order in order_history:
        for item in (root_order, *(root_order.get("legs") or [])):
            if (item.get("side") == "sell" and item.get("status") == "filled"
                    and item.get("id") and item.get("filled_at") and item.get("filled_qty")):
                filled_sells[item["id"]] = {
                    "ticker": item["symbol"], "qty": item["filled_qty"], "filled_at": item["filled_at"],
                }
    snapshot = {
        "generated_at": now.isoformat(),
        "positions_at_scan": {p["symbol"]: p["qty"] for p in positions},
        "recent_filled_sells": list(filled_sells.values()),
        "projected_risk_after_orders": {
            "total": existing_risk,
            "available": max(0, equity * MAX_TOTAL_OPEN_RISK - existing_risk),
        },
        "mode": "ALPACA_PAPER_ONLY",
        "scan_type": "intraday" if intraday else "daily",
        "asset_screen": asset_screen,
        "signal_scan_at": payload["generated_at"],
        "equity": float(account_after["equity"]),
        "cash": float(account_after["cash"]),
        "buying_power": float(account_after["buying_power"]),
        "positions": [
            {"ticker": p["symbol"], "shares": p["qty"],
             "entry": float(p["avg_entry_price"]),
             "market_value": float(p["market_value"]),
             "unrealized_pl": float(p["unrealized_pl"])}
            for p in positions_after
        ],
        "orders_submitted_this_run": new_orders,
        "entry_metadata_summary": {ticker: {"status": item.get("status"), "original_stop": item.get("original_stop"), "original_3r_target": item.get("original_3r_target"), "entry_filled_at": item.get("entry_filled_at")} for ticker, item in entry_metadata.items()},
        "execution_diagnostics": diagnostics,
        "position_lifecycle_audit": lifecycle_audit,
        "bracket_relationship_audit": bracket_relationship_audit,
        "protective_coverage": coverage,
        "strategy_operations_audit": {"swing_mode": "ALPACA_PAPER_ONLY", "intraday_mode": "DRY_RUN_BY_SEPARATE_WORKFLOW", "account_separation_verified": slot_audit["account_separation_verified"], "reservation_reason": slot_audit["reason"], "intraday_reserved_slots": intraday_reserved_slots, "intraday_execution_verified": False, "note": "Independent PAPER account audit controls slot reservation; intraday execution remains disabled."},
        "legacy_stop_plans": legacy_stop_plans,
        "atr_stop_recommendations": atr_stop_recommendations,
        "protective_stop_dry_run": protective_stop_dry_run,
        "ford_protective_execution_readiness": ford_readiness,
        "ford_broker_reconciliation": ford_broker_checks,
        "ford_protective_stop_submission": ford_stop_submission,
        "ford_protective_order_status": ford_order_status,
    }
    if intraday:
        snapshot["manual_signal_sizes"] = manual_signal_sizes(
            payload.get("signals", []), asset_screen, equity,
            min(buying_power, snapshot["cash"], snapshot["buying_power"]),
            snapshot["projected_risk_after_orders"]["available"], last_equity)
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "alpaca_paper.json").write_text(json.dumps(snapshot, indent=2) + "\n")
    print(f"Paper sync complete; {len(new_orders)} new orders submitted")


if __name__ == "__main__":
    main()
