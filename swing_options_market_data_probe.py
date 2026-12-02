"""Manual, GET-only Alpaca PAPER options data entitlement diagnostic.

No order endpoints, no trading decisions, no secrets or account IDs in output.
A returned snapshot is NOT proof that live bid/ask quotes are entitled.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, quote
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"
UNDERLYING = "SPY"


def summarize_contracts(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("option_contracts"), list):
        raise ValueError("Unexpected contract response")
    contracts = payload["option_contracts"]
    usable = [x for x in contracts if isinstance(x, dict) and isinstance(x.get("symbol"), str)
              and x.get("symbol") and x.get("status") == "active"]
    return {
        "contracts_returned": len(contracts),
        "active_contracts_returned": len(usable),
        "pagination_present": bool(payload.get("next_page_token")),
        "sample_contract_symbol": usable[0]["symbol"] if usable else None,
    }


def summarize_snapshot(payload, symbol):
    if not isinstance(payload, dict):
        raise ValueError("Unexpected snapshot response")
    snapshots = payload.get("snapshots")
    if not isinstance(snapshots, dict):
        raise ValueError("Missing snapshots object")
    item = snapshots.get(symbol)
    if not isinstance(item, dict):
        return {"snapshot_returned": False, "quote_present": False, "trade_present": False}
    q = item.get("latestQuote")
    t = item.get("latestTrade")
    quote_present = isinstance(q, dict) and q.get("bp") is not None and q.get("ap") is not None
    return {"snapshot_returned": True, "quote_present": quote_present,
            "trade_present": isinstance(t, dict), "quote_timestamp_present": bool(q.get("t")) if isinstance(q, dict) else False}


def get_json(url, key, secret):
    req = Request(url, headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                                "Accept": "application/json"}, method="GET")
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def main():
    if os.environ.get("ALPACA_PAPER_ORDERS") != "0" or os.environ.get("INTRADAY_PAPER_ORDERS") != "0":
        raise SystemExit("Read-only safety variables missing")
    key, secret = os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing PAPER credentials")
    today = datetime.now(timezone.utc).date()
    start, end = today + timedelta(days=30), today + timedelta(days=60)
    params = urlencode({"underlying_symbols": UNDERLYING, "status": "active",
                        "expiration_date_gte": start.isoformat(),
                        "expiration_date_lte": end.isoformat(), "limit": 100})
    try:
        contracts = summarize_contracts(get_json(PAPER + "/v2/options/contracts?" + params, key, secret))
    except HTTPError as e:
        print(json.dumps({"mode": "READ_ONLY", "orders_enabled": False, "stage": "contracts",
                          "http_status": e.code, "result": "unavailable"}, sort_keys=True))
        raise SystemExit(1)
    except (URLError, TimeoutError, ValueError):
        raise SystemExit("Contracts GET failed; no orders attempted")
    sample = contracts.pop("sample_contract_symbol")
    result = {"mode": "SWING_PAPER_OPTIONS_MARKET_DATA_GET_ONLY",
              "orders_enabled": False, "underlying": UNDERLYING,
              "contracts": contracts, "snapshot": "not_attempted"}
    if sample:
        # Symbol never printed; GET-only quote entitlement diagnostic.
        try:
            raw = get_json(DATA + "/v1beta1/options/snapshots?" +
                           urlencode({"symbols": sample, "limit": 1}), key, secret)
            result["snapshot"] = summarize_snapshot(raw, sample)
        except HTTPError as e:
            result["snapshot"] = {"result": "unavailable", "http_status": e.code}
        except (URLError, TimeoutError, ValueError):
            result["snapshot"] = {"result": "unavailable_or_invalid_response"}
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
