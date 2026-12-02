"""GET-only open-interest schema diagnostic. Aggregate type/band counts only.

No contract symbols, raw values, prices, identifiers, credentials, or orders.
This does NOT change the fail-closed options liquidity screener.
"""
import json
import os
from collections import Counter
from decimal import Decimal, InvalidOperation
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from swing_options_market_data_probe import PAPER, UNDERLYING, get_json

MAX_SAMPLES = 100


def categorize_oi(contract):
    if not isinstance(contract, dict) or "open_interest" not in contract:
        return "missing"
    value = contract["open_interest"]
    if value is None:
        return "null"
    if type(value) is bool:
        return "boolean_invalid"
    if type(value) is int:
        kind = "integer"
    elif type(value) is str:
        kind = "string"
        if not value or value.strip() != value or not value.isascii() or not value.isdecimal():
            return "string_invalid"
    else:
        return "other_type_invalid"
    try:
        num = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return kind + "_invalid"
    if not num.is_finite() or num != num.to_integral_value() or num < 0:
        return kind + "_invalid"
    if num < 100:
        return kind + "_below_100"
    return kind + "_at_least_100"


def summarize_oi(contracts):
    if not isinstance(contracts, list):
        raise ValueError("Malformed contracts payload")
    counts = Counter(categorize_oi(c) for c in contracts)
    return {"sampled": len(contracts), "open_interest_categories": dict(sorted(counts.items())),
            "current_validator_accepts": counts["integer_at_least_100"],
            "numeric_string_at_least_100_not_yet_accepted": counts["string_at_least_100"]}


def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only safety gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    today = datetime.now(timezone.utc).date()
    params = urlencode({"underlying_symbols": UNDERLYING, "status": "active",
                        "expiration_date_gte": (today + timedelta(days=30)).isoformat(),
                        "expiration_date_lte": (today + timedelta(days=60)).isoformat(),
                        "limit": MAX_SAMPLES})
    try:
        data = get_json(PAPER + "/v2/options/contracts?" + params, key, secret)
        items = data.get("option_contracts")
        if not isinstance(items, list):
            raise ValueError("Malformed response")
        selected = [c for c in items if isinstance(c, dict) and c.get("status") == "active"][:MAX_SAMPLES]
        result = summarize_oi(selected)
        result.update({"mode": "SWING_PAPER_OI_SCHEMA_GET_ONLY", "orders_enabled": False,
                       "additional_pages": bool(data.get("next_page_token")),
                       "not_a_trade_recommendation": True})
        print(json.dumps(result, sort_keys=True))
    except HTTPError as exc:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False,
                          "http_status": exc.code, "result": "unavailable"}))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError):
        raise SystemExit("Read-only OI schema probe failed; no orders attempted")


if __name__ == "__main__":
    main()
