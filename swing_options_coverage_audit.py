"""GET-only multi-contract options data coverage audit. No order endpoints.

Diagnostic samples are not recommendations. Never prints symbols, prices,
account identifiers or credentials. Missing data always fails closed.
"""
import json
import os
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode

from swing_options_liquidity_probe import inspect_sample
from swing_options_market_data_probe import PAPER, DATA, UNDERLYING, get_json

MAX_SAMPLES = 5


def summarize_coverage(contracts, snapshots, now):
    if not isinstance(contracts, list) or not isinstance(snapshots, dict):
        raise ValueError("Malformed audit payload")
    counts = Counter()
    for contract in contracts:
        if not isinstance(contract, dict) or not isinstance(contract.get("symbol"), str):
            continue
        symbol = contract["symbol"]
        if not symbol:
            continue
        counts["sampled"] += 1
        counts["contract_open_interest_field_present"] += int("open_interest" in contract)
        counts["snapshot_returned"] += int(isinstance(snapshots.get(symbol), dict))
        result = inspect_sample(contract, snapshots.get(symbol), now)
        counts["eligible_for_further_review"] += int(result["eligible_for_further_review"])
        for reason in set(result["reasons"]):
            counts["reason_" + reason] += 1
    return {"sampled": counts["sampled"],
            "contract_open_interest_field_present": counts["contract_open_interest_field_present"],
            "snapshot_returned": counts["snapshot_returned"],
            "eligible_for_further_review": counts["eligible_for_further_review"],
            "rejection_reasons": {k.removeprefix("reason_"): v for k, v in sorted(counts.items()) if k.startswith("reason_")}}


def main():
    if os.getenv("ALPACA_PAPER_ORDERS") != "0" or os.getenv("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only safety gate failed")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    now = datetime.now(timezone.utc)
    params = urlencode({"underlying_symbols": UNDERLYING, "status": "active",
                        "expiration_date_gte": (now.date()+timedelta(days=30)).isoformat(),
                        "expiration_date_lte": (now.date()+timedelta(days=60)).isoformat(), "limit": 100})
    try:
        raw = get_json(PAPER + "/v2/options/contracts?" + params, key, secret)
        items = raw.get("option_contracts")
        if not isinstance(items, list):
            raise ValueError("Missing contract list")
        selected = [x for x in items if isinstance(x, dict) and x.get("status") == "active"
                    and isinstance(x.get("symbol"), str) and x["symbol"]][:MAX_SAMPLES]
        symbols = [x["symbol"] for x in selected]
        snapshots = {}
        if symbols:
            data = get_json(DATA + "/v1beta1/options/snapshots?" +
                            urlencode({"symbols": ",".join(symbols), "limit": MAX_SAMPLES}), key, secret)
            snapshots = data.get("snapshots")
            if not isinstance(snapshots, dict):
                raise ValueError("Missing snapshots mapping")
        result = summarize_coverage(selected, snapshots, now)
        result.update({"mode": "SWING_PAPER_OPTIONS_COVERAGE_GET_ONLY", "orders_enabled": False,
                       "underlying": UNDERLYING, "contract_page_has_more": bool(raw.get("next_page_token")),
                       "market_session_not_verified": True,
                       "not_a_trade_recommendation": True})
        print(json.dumps(result, sort_keys=True))
    except HTTPError as e:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False, "http_status": e.code,
                          "result": "unavailable"}))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError):
        raise SystemExit("GET-only coverage audit unavailable; no orders attempted")


if __name__ == "__main__":
    main()
