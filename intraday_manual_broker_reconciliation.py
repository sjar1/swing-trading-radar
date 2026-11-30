"""Read-only dedicated PAPER broker/Supabase reconciliation, sanitized output."""
import json
import os
import sys
from intraday_account_identity import verify_account_identity, AccountIdentityBlocked
from intraday_engine import api, PAPER
from intraday_broker_db_audit import main as audit_main

def main():
    required=("ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET",
              "INTRADAY_DATABASE_URL","ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID")
    missing=[key for key in required if not os.getenv(key)]
    if missing:
        print(json.dumps({"status":"blocked","reason":"required_secret_missing",
                          "missing_secret_names":missing,"execution_enabled":False}))
        return 2
    try:
        identity=verify_account_identity(api_fn=api,base=PAPER,
                   expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"])
    except (AccountIdentityBlocked, Exception) as exc:
        print(json.dumps({"status":"blocked","reason":type(exc).__name__,
                          "execution_enabled":False}))
        return 3
    print(json.dumps({"status":"identity_verified_read_only",**identity},sort_keys=True))
    return audit_main()

if __name__=="__main__":
    sys.exit(main())
