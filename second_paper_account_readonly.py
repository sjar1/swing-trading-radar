"""Read-only, sanitized Alpaca PAPER account capability check. No order endpoints."""
import json
import os
from decimal import Decimal, InvalidOperation
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = "https://paper-api.alpaca.markets/v2/account"


def safe_decimal(value):
    try:
        v = Decimal(str(value))
        return str(v) if v.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def fetch_account(key, secret):
    req = Request(BASE, headers={"APCA-API-KEY-ID": key,
                                 "APCA-API-SECRET-KEY": secret}, method="GET")
    with urlopen(req, timeout=20) as response:
        return json.load(response)


def summarize(second, first=None):
    multiplier = safe_decimal(second.get("multiplier"))
    # Alpaca's multiplier indicates margin buying-power configuration,
    # but does not alone establish every regulatory/day-trading permission.
    return {
        "mode": "PAPER_READ_ONLY",
        "account_status": second.get("status") if second.get("status") in
                          ("ACTIVE", "INACTIVE", "ONBOARDING", "SUBMITTED", "REJECTED") else "UNKNOWN",
        "equity": safe_decimal(second.get("equity")),
        "cash": safe_decimal(second.get("cash")),
        "buying_power": safe_decimal(second.get("buying_power")),
        "daytrading_buying_power": safe_decimal(second.get("daytrading_buying_power")),
        "regt_buying_power": safe_decimal(second.get("regt_buying_power")),
        "multiplier": multiplier,
        "margin_configuration": ("MARGIN_MULTIPLIER_INDICATED" if multiplier is not None
                                 and Decimal(multiplier) > 1 else
                                 "NO_MARGIN_MULTIPLIER_INDICATED" if multiplier is not None
                                 else "UNVERIFIED"),
        "pattern_day_trader": second.get("pattern_day_trader") if isinstance(
            second.get("pattern_day_trader"), bool) else None,
        "trading_blocked": second.get("trading_blocked") if isinstance(
            second.get("trading_blocked"), bool) else None,
        "account_separation_verified": (
            isinstance(second.get("id"), str) and bool(second["id"])
            and isinstance(first, dict) and isinstance(first.get("id"), str)
            and bool(first["id"]) and second["id"] != first["id"]),
        "first_account_comparison_available": first is not None,
        "orders_submitted": 0,
        "execution_enabled": False,
        "execution_ready": False,
        "account_type_note": "Multiplier is indicative; verify cash/margin and day-trading restrictions with Alpaca.",
    }


def main():
    key = os.environ.get("ALPACA_INTRADAY_API_KEY", "")
    secret = os.environ.get("ALPACA_INTRADAY_API_SECRET", "")
    if not key or not secret:
        raise SystemExit("BLOCKED: dedicated second-account PAPER secrets unavailable")
    try:
        second = fetch_account(key, secret)
        first_key = os.environ.get("ALPACA_API_KEY", "")
        first_secret = os.environ.get("ALPACA_API_SECRET", "")
        first = fetch_account(first_key, first_secret) if first_key and first_secret else None
        report = summarize(second, first)
    except HTTPError as exc:
        raise SystemExit("BLOCKED: PAPER account GET returned HTTP " + str(exc.code)) from None
    except Exception:
        raise SystemExit("BLOCKED: PAPER account GET failed (details suppressed)") from None
    print(json.dumps(report, sort_keys=True))
    if report["account_status"] != "ACTIVE" or not report["account_separation_verified"]:
        raise SystemExit("BLOCKED: second account identity or active status not verified")


if __name__ == "__main__":
    main()
