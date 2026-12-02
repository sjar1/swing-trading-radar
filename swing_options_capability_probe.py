"""Read-only Alpaca SWING PAPER options capability probe.

Only GET /v2/account; never reads options positions or sends orders.
Prints sanitized capability flags, never credentials or account identifiers.
"""
import json
import os
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

PAPER_HOST = "https://paper-api.alpaca.markets"


def sanitize_account(account):
    if not isinstance(account, dict):
        raise ValueError("Unexpected account payload")
    level = account.get("options_trading_level")
    approved = account.get("options_approved_level")
    return {
        "mode": "SWING_PAPER_OPTIONS_READ_ONLY",
        "orders_enabled": False,
        "account_status": account.get("status") if account.get("status") in ("ACTIVE", "INACTIVE") else "unverified",
        "options_trading_level": level if type(level) is int and 0 <= level <= 3 else None,
        "options_approved_level": approved if type(approved) is int and 0 <= approved <= 3 else None,
        "options_buying_power_available": account.get("options_buying_power") is not None,
        "note": "Account-level permissions only; not contract data or order-class approval.",
    }


def main():
    key = os.environ.get("ALPACA_API_KEY")
    secret = os.environ.get("ALPACA_API_SECRET")
    if not key or not secret:
        raise SystemExit("Missing SWING PAPER credentials; no request made")
    req = Request(
        PAPER_HOST + "/v2/account",
        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret,
                 "Accept": "application/json"},
        method="GET",
    )
    try:
        with urlopen(req, timeout=15) as response:
            account = json.load(response)
    except (HTTPError, URLError, TimeoutError):
        raise SystemExit("PAPER account GET failed; no orders attempted")
    print(json.dumps(sanitize_account(account), sort_keys=True))


if __name__ == "__main__":
    main()
