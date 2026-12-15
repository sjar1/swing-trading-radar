"""Read-only one-order PAPER preflight; never authorizes submission.

An empty snapshot cannot prove account exclusivity or historical completeness.
This report is diagnostic only, and intentionally keeps execution blocked.
"""
import json
import os
import sys
from intraday_engine import api, PAPER
from intraday_account_identity import verify_account_identity,AccountIdentityBlocked

class PreflightBlocked(RuntimeError):
    pass

def inspect(*,get,expected_account_id):
    if not callable(get) or not isinstance(expected_account_id,str) or not expected_account_id.strip():
        raise PreflightBlocked("missing_identity_or_reader")
    try:
        identity=verify_account_identity(api_fn=lambda base,path:get(path),
            base=PAPER,expected_account_id=expected_account_id)
    except AccountIdentityBlocked as exc:
        raise PreflightBlocked("account_identity_mismatch") from exc
    try:
        account=get("/v2/account")
        positions=get("/v2/positions")
        open_orders=get("/v2/orders?status=open&limit=500&nested=true")
    except Exception as exc:
        raise PreflightBlocked("broker_read_ambiguous") from exc
    expected=expected_account_id.strip()
    if not isinstance(account,dict) or expected not in (account.get("id"),account.get("account_number")):
        raise PreflightBlocked("account_identity_changed")
    if account.get("status")!="ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"):
        raise PreflightBlocked("account_not_active")
    if not isinstance(positions,list) or not isinstance(open_orders,list) or len(open_orders)>=500:
        raise PreflightBlocked("incomplete_broker_snapshot")
    if any(not isinstance(p,dict) or not isinstance(p.get("symbol"),str) for p in positions):
        raise PreflightBlocked("invalid_positions")
    if any(not isinstance(o,dict) or not isinstance(o.get("id"),str) or not o["id"] for o in open_orders):
        raise PreflightBlocked("invalid_open_orders")
    if len({o["id"] for o in open_orders})!=len(open_orders):
        raise PreflightBlocked("duplicate_open_orders")
    if positions or open_orders:
        raise PreflightBlocked("account_not_empty")
    return {"status":"READ_ONLY_PREFLIGHT_PASSED","account_identity_verified":identity["account_identity_verified"],
            "positions":0,"open_orders":0,"account_isolated_certified":False,
            "history_complete":False,"flatten_executor_verified":False,
            "execution_enabled":False,"broker_writes":0}

def main():
    keys=("ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET",
          "ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID")
    if not all(os.getenv(k) for k in keys):
        print(json.dumps({"status":"BLOCKED","reason":"missing_paper_credentials",
                          "execution_enabled":False,"broker_writes":0}))
        return 3
    try:
        result=inspect(get=lambda path:api(PAPER,path),
                       expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"])
        print(json.dumps(result,sort_keys=True))
        return 0
    except PreflightBlocked as exc:
        allowed={"missing_identity_or_reader","account_identity_mismatch",
                 "account_identity_changed","account_not_active",
                 "broker_read_ambiguous","incomplete_broker_snapshot",
                 "invalid_positions","invalid_open_orders",
                 "duplicate_open_orders","account_not_empty"}
        reason=str(exc)
        print(json.dumps({"status":"BLOCKED","reason":reason if reason in allowed else "validation_failed",
                          "execution_enabled":False,"broker_writes":0},sort_keys=True))
        return 3
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","reason":"unexpected_error",
                          "error_type":type(exc).__name__,
                          "execution_enabled":False,"broker_writes":0},sort_keys=True))
        return 3

if __name__=="__main__":
    sys.exit(main())
