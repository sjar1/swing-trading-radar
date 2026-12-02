"""GET-only, fail-closed option liquidity diagnostic; never places orders.

Uses one active SPY contract as a *sample*, not a recommended trade.
No order APIs, no contract symbols, account IDs, prices or secrets in logs.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from swing_options_market_data_probe import PAPER, DATA, UNDERLYING, get_json
from swing_options_screen import MAX_SPREAD_PCT, MIN_OPEN_INTEREST, MIN_VOLUME, MAX_QUOTE_AGE_SECONDS
from swing_options_oi_parser import parse_open_interest


def positive_decimal(v):
    try:
        d = Decimal(str(v))
        return d if d.is_finite() and d > 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def inspect_sample(contract, snapshot, now):
    reasons = []
    if not isinstance(now, datetime) or now.tzinfo is None:
        return {"eligible_for_further_review": False, "reasons": ["invalid_audit_time"]}
    if not isinstance(contract, dict) or not isinstance(snapshot, dict):
        return {"eligible_for_further_review": False, "reasons": ["invalid_payload"]}
    q = snapshot.get("latestQuote")
    bar = snapshot.get("dailyBar")
    if not isinstance(q, dict):
        return {"eligible_for_further_review": False, "reasons": ["missing_quote"]}
    bid, ask = positive_decimal(q.get("bp")), positive_decimal(q.get("ap"))
    if bid is None or ask is None or bid > ask:
        reasons.append("invalid_bid_ask")
    elif (ask - bid) / ((ask + bid) / 2) > MAX_SPREAD_PCT:
        reasons.append("wide_bid_ask")
    try:
        ts = datetime.fromisoformat(q["t"].replace("Z", "+00:00"))
        if ts.tzinfo is None:
            reasons.append("stale_quote")
        else:
            age = (now.astimezone(timezone.utc) - ts.astimezone(timezone.utc)).total_seconds()
            if not 0 <= age <= MAX_QUOTE_AGE_SECONDS:
                reasons.append("stale_quote")
    except (KeyError, AttributeError, ValueError, TypeError):
        reasons.append("missing_quote_timestamp")
    oi = parse_open_interest(contract.get("open_interest"))
    if oi is None or oi < MIN_OPEN_INTEREST:
        reasons.append("open_interest_unverified_or_low")
    volume = bar.get("v") if isinstance(bar, dict) else None
    if type(volume) is not int or volume < MIN_VOLUME:
        reasons.append("volume_unverified_or_low")
    return {"eligible_for_further_review": not reasons, "reasons": reasons,
            "quote_fresh": not any(x in reasons for x in ("stale_quote", "missing_quote_timestamp")),
            "open_interest_verified": oi is not None,
            "volume_verified": type(volume) is int}


def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only safety gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    now = datetime.now(timezone.utc)
    params = urlencode({"underlying_symbols": UNDERLYING, "status": "active",
                        "expiration_date_gte": (now.date()+timedelta(days=30)).isoformat(),
                        "expiration_date_lte": (now.date()+timedelta(days=60)).isoformat(),
                        "limit": 100})
    try:
        contracts = get_json(PAPER + "/v2/options/contracts?" + params, key, secret)
        items = contracts.get("option_contracts", [])
        if not isinstance(items, list):
            raise ValueError("Malformed contract response")
        sample = next((x for x in items if isinstance(x, dict) and x.get("status") == "active"
                       and isinstance(x.get("symbol"), str) and x["symbol"]), None)
        if sample is None:
            print(json.dumps({"mode": "READ_ONLY", "eligible_for_further_review": False,
                              "reasons": ["no_active_sample_contract"], "orders_enabled": False}))
            return
        symbol = sample["symbol"]
        raw = get_json(DATA + "/v1beta1/options/snapshots?" +
                       urlencode({"symbols": symbol, "limit": 1}), key, secret)
        snapshots = raw.get("snapshots", {})
        snapshot = snapshots.get(symbol) if isinstance(snapshots, dict) else None
        result = inspect_sample(sample, snapshot, now)
        result.update({"mode": "SWING_PAPER_OPTIONS_LIQUIDITY_GET_ONLY",
                       "orders_enabled": False, "sample_count": 1,
                       "not_a_trade_recommendation": True})
        print(json.dumps(result, sort_keys=True))
    except HTTPError as e:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False,
                          "result": "http_error", "http_status": e.code}))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError):
        raise SystemExit("Read-only liquidity probe unavailable; no orders attempted")


if __name__ == "__main__":
    main()
