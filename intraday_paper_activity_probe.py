"""Manual, read-only Alpaca PAPER FILL activity probe.

Only aggregate counts are printed. No database or broker writes. Activity
pagination is bounded and never certifies full account-history completeness.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from intraday_engine import api, PAPER
from intraday_account_identity import verify_account_identity, AccountIdentityBlocked
from intraday_paper_activity_reader import ActivityHistoryBlocked

def run():
    if not all(os.getenv(k) for k in ("ALPACA_INTRADAY_API_KEY",
            "ALPACA_INTRADAY_API_SECRET","ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID")):
        raise ActivityHistoryBlocked("missing_paper_credentials_or_account_pin")
    # Use the established account identity gate: the pinned secret may hold
    # Alpaca's UUID id or its account_number. Neither value is logged.
    try:
        identity=verify_account_identity(
            api_fn=api,base=PAPER,
            expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"])
    except AccountIdentityBlocked as exc:
        raise ActivityHistoryBlocked("account_identity_mismatch") from exc
    if identity.get("account_identity_verified") is not True:
        raise ActivityHistoryBlocked("account_identity_mismatch")
    # Recheck account status through a separate broker read. Require a stable
    # identity on this second snapshot as well, not just an ACTIVE status.
    account=api(PAPER,"/v2/account")
    expected=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"].strip()
    if not isinstance(account,dict) or expected not in (
            account.get("id"),account.get("account_number")):
        raise ActivityHistoryBlocked("account_identity_mismatch")
    if account.get("status")!="ACTIVE":
        raise ActivityHistoryBlocked("paper_account_not_active")
    # Manual lookback only; bounded to avoid unbounded account-history reads.
    raw_days=os.getenv("INTRADAY_ACTIVITY_LOOKBACK_DAYS","1")
    if raw_days not in {"1","3","7","14","30"}:
        raise ActivityHistoryBlocked("invalid_lookback_days")
    lookback_days=int(raw_days)
    now=datetime.now(timezone.utc)
    start=(now-timedelta(days=lookback_days)).isoformat()
    end=now.isoformat()
    from urllib.parse import urlencode
    from decimal import Decimal,InvalidOperation
    seen=set()
    pages=0
    count=0
    token=None
    while pages<10:
        query=dict(after=start,until=end,direction="asc",page_size=100)
        if token is not None:
            query["page_token"]=token
        rows=api(PAPER,"/v2/account/activities/FILL?"+urlencode(query))
        if not isinstance(rows,list) or len(rows)>100:
            raise ActivityHistoryBlocked("invalid_broker_activity_page")
        pages+=1
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not row["id"] or row["id"] in seen:
                raise ActivityHistoryBlocked("duplicate_or_invalid_fill")
            seen.add(row["id"])
            if not isinstance(row.get("order_id"),str) or not row["order_id"] or not isinstance(row.get("symbol"),str) or row.get("side") not in ("buy","sell"):
                raise ActivityHistoryBlocked("invalid_fill_identity")
            try:
                qty=Decimal(str(row["qty"]))
            except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
                raise ActivityHistoryBlocked("invalid_fill_qty") from exc
            if not qty.is_finite() or qty<=0:
                raise ActivityHistoryBlocked("invalid_fill_qty")
            count+=1
        if len(rows)<100:
            return dict(status="READ_ONLY_WINDOW_CHECK_PASSED",lookback_days=lookback_days,fill_count=count,
                        pages=pages,window_pages_complete=True,
                        account_history_complete=False,position_attribution_certified=False,
                        execution_enabled=False,broker_writes=0)
        token=rows[-1]["id"]
    raise ActivityHistoryBlocked("activity_page_limit_reached")

if __name__=="__main__":
    try:
        print(json.dumps(run(),sort_keys=True))
    except ActivityHistoryBlocked as exc:
        # Errors here contain only fixed, developer-authored reason codes.
        reason=str(exc)
        allowed={
            "missing_paper_credentials_or_account_pin",
            "account_identity_mismatch","paper_account_not_active",
            "invalid_broker_activity_page","duplicate_or_invalid_fill",
            "invalid_fill_identity","invalid_fill_qty",
            "activity_page_limit_reached","invalid_lookback_days",
        }
        print(json.dumps({"status":"BLOCKED",
                          "reason":reason if reason in allowed else "unclassified_validation_failure",
                          "execution_enabled":False,"broker_writes":0}))
        sys.exit(3)
    except Exception as exc:
        # Never echo exceptions from network/HTTP clients: they can contain URLs
        # or other response data. Only disclose the exception class.
        print(json.dumps({"status":"BLOCKED","reason":"broker_request_or_unexpected_error",
                          "error_type":type(exc).__name__,
                          "execution_enabled":False,"broker_writes":0}))
        sys.exit(3)
