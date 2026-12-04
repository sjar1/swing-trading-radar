"""Read-only intraday pilot preflight with independent PAPER account separation."""
import json
import os
import sys
from urllib.request import Request, urlopen
from intraday_account_identity import verify_account_identity
from intraday_guarded_blocked_bootstrap import ensure_distinct_accounts
from intraday_engine import PAPER, api
from intraday_pilot_preflight import main as pilot_preflight

def main():
    required=("ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET",
              "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","ALPACA_API_KEY",
              "ALPACA_API_SECRET","INTRADAY_DATABASE_URL")
    if any(not os.getenv(k) for k in required):
        print("BLOCKED: required preflight credentials missing")
        return 2
    try:
        verify_account_identity(api_fn=api,base=PAPER,
                                expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"])
        intraday=api(PAPER,"/v2/account")
        request=Request(PAPER+"/v2/account",headers={
            "APCA-API-KEY-ID":os.environ["ALPACA_API_KEY"],
            "APCA-API-SECRET-KEY":os.environ["ALPACA_API_SECRET"]},method="GET")
        with urlopen(request,timeout=15) as response:
            swing=json.loads(response.read())
        ensure_distinct_accounts(intraday.get("id"),swing.get("id"))
        intraday_ids={x for x in (intraday.get("id"),intraday.get("account_number")) if isinstance(x,str) and x.strip()}
        swing_ids={x for x in (swing.get("id"),swing.get("account_number")) if isinstance(x,str) and x.strip()}
        if not intraday_ids or not swing_ids or intraday_ids & swing_ids:
            raise ValueError("shared_or_unverifiable_paper_account")
        print("Account isolation verified (read only, identifiers hidden)")
    except Exception as exc:
        print("BLOCKED: preflight identity check failed ("+type(exc).__name__+")")
        return 3
    return pilot_preflight()

if __name__=="__main__":
    sys.exit(main())
