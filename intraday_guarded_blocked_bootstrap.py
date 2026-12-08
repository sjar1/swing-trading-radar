"""Explicitly approved, fail-closed PAPER session initialization.

Creates only a BLOCKED Supabase session via the existing bootstrap. It never
unblocks trading and never submits any broker orders.
"""
import hmac
import json
import os
import sys
from urllib.request import Request, urlopen

from intraday_account_identity import verify_account_identity
from intraday_engine import PAPER, api
from intraday_session_bootstrap import main as bootstrap_main


def ensure_distinct_accounts(intraday_id, swing_id):
    if not isinstance(intraday_id, str) or not intraday_id.strip():
        raise ValueError("intraday_account_id_missing")
    if not isinstance(swing_id, str) or not swing_id.strip():
        raise ValueError("swing_account_id_missing")
    if hmac.compare_digest(intraday_id, swing_id):
        raise ValueError("shared_paper_account_blocked")
    return True


def main():
    required = ("ALPACA_INTRADAY_API_KEY", "ALPACA_INTRADAY_API_SECRET",
                "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "INTRADAY_DATABASE_URL",
                "ALPACA_API_KEY", "ALPACA_API_SECRET")
    if any(not os.getenv(name) for name in required):
        print("BLOCKED: one or more required secrets missing")
        return 2
    try:
        verify_account_identity(api_fn=api, base=PAPER,
                                expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"])
        intraday = api(PAPER, "/v2/account")
        request = Request(PAPER + "/v2/account", headers={
            "APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
            "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]},
            method="GET")
        with urlopen(request, timeout=15) as response:
            swing = json.loads(response.read())
        ensure_distinct_accounts(intraday.get("id"), swing.get("id"))
        # Also reject cross-field matches: Alpaca UUIDs and account numbers
        # are both recognized identifiers in account identity configuration.
        intraday_ids = {x for x in (intraday.get("id"), intraday.get("account_number")) if isinstance(x, str) and x.strip()}
        swing_ids = {x for x in (swing.get("id"), swing.get("account_number")) if isinstance(x, str) and x.strip()}
        if not intraday_ids or not swing_ids or intraday_ids & swing_ids:
            raise ValueError("shared_or_unverifiable_paper_account")
        print("Verified distinct swing/intraday PAPER broker identities; no account identifiers logged")
    except Exception as exc:
        print("BLOCKED: account isolation failed (" + type(exc).__name__ + ")")
        return 3
    return bootstrap_main()


if __name__ == "__main__":
    sys.exit(main())
