"""Manual, read-only PAPER broker evidence integration.

Fetches pinned account identity, open orders, positions, and bounded FILL
activities. Only aggregate counts and conflict indicators are emitted.
Does not certify historical completeness, account exclusivity, or attribution.
"""
import json,os,sys
from datetime import datetime,timedelta,timezone
from urllib.parse import urlencode
from decimal import Decimal,InvalidOperation
from intraday_engine import api,PAPER
from intraday_paper_order_history_reader import fetch as fetch_order_history, OrderHistoryBlocked
class EvidenceBlocked(RuntimeError):pass

def inspect(*,get,expected_account_id,after,until,page_size=100,max_pages=10):
    if not callable(get) or not isinstance(expected_account_id,str) or not expected_account_id.strip():
        raise EvidenceBlocked("missing_account_pin_or_reader")
    if not isinstance(after,str) or not isinstance(until,str) or not after<until:
        raise EvidenceBlocked("invalid_window")
    if type(page_size) is not int or not 1<=page_size<=100 or type(max_pages) is not int or not 1<=max_pages<=10:
        raise EvidenceBlocked("invalid_pagination_bounds")
    try:
        account=get("/v2/account")
        orders=get("/v2/orders?status=open&limit=500&nested=true")
        positions=get("/v2/positions")
    except Exception as exc:
        raise EvidenceBlocked("broker_snapshot_failed") from exc
    if not isinstance(account,dict) or expected_account_id.strip() not in (account.get("id"),account.get("account_number")):
        raise EvidenceBlocked("account_identity_mismatch")
    if account.get("status")!="ACTIVE" or account.get("trading_blocked") is not False or account.get("account_blocked") is not False:
        raise EvidenceBlocked("account_not_verified_active")
    if not isinstance(orders,list) or len(orders)>=500 or not isinstance(positions,list):
        raise EvidenceBlocked("snapshot_incomplete")
    if any(not isinstance(o,dict) or not isinstance(o.get("id"),str) or not o["id"] or not isinstance(o.get("client_order_id"),str) or not isinstance(o.get("symbol"),str) for o in orders):
        raise EvidenceBlocked("invalid_open_order")
    if len({o["id"] for o in orders})!=len(orders):
        raise EvidenceBlocked("duplicate_order")
    if any(not isinstance(p,dict) or not isinstance(p.get("symbol"),str) or not p["symbol"] for p in positions):
        raise EvidenceBlocked("invalid_position")
    try:
        order_history=fetch_order_history(get=get,broker_base=PAPER,
            account_verified=True,after=after,until=until)
    except OrderHistoryBlocked as exc:
        raise EvidenceBlocked("order_history_unverified") from exc
    seen=set()
    token=None
    count=0
    foreign=0
    for page in range(max_pages):
        query={"after":after,"until":until,"direction":"asc","page_size":page_size}
        if token is not None:query["page_token"]=token
        try:
            rows=get("/v2/account/activities/FILL?"+urlencode(query))
        except Exception as exc:
            raise EvidenceBlocked("fill_page_failed") from exc
        if not isinstance(rows,list) or len(rows)>page_size:
            raise EvidenceBlocked("invalid_fill_page")
        for row in rows:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or not row["id"] or row["id"] in seen or not isinstance(row.get("order_id"),str) or not row["order_id"] or not isinstance(row.get("symbol"),str) or row.get("side") not in ("buy","sell"):
                raise EvidenceBlocked("invalid_fill_identity")
            seen.add(row["id"])
            try:qty=Decimal(str(row["qty"]))
            except (KeyError,TypeError,ValueError,InvalidOperation) as exc:
                raise EvidenceBlocked("invalid_fill_quantity") from exc
            if not qty.is_finite() or qty<=0:raise EvidenceBlocked("invalid_fill_quantity")
            count+=1
        if len(rows)<page_size:
            return {"status":"READ_ONLY_BOUNDED_EVIDENCE_OBSERVED",
                    "account_identity_verified":True,
                    "open_orders":len(orders),"positions":len(positions),
                    "open_intraday_client_ids":sum(o["client_order_id"].startswith("intraday-") for o in orders),
                    "open_non_intraday_client_ids":sum(not o["client_order_id"].startswith("intraday-") for o in orders),
                    "fill_events_in_window":count,"fill_pages":page+1,
                    "historical_orders_in_window":order_history["window_order_count"],
                    "order_window_pages_complete":order_history["window_pages_complete"],
                    "window_pages_complete":True,"account_history_complete":False,
                    "account_exclusive_use_verified":False,
                    "position_attribution_certified":False,"safe_to_trade":False,
                    "execution_enabled":False,"broker_writes":0,"database_writes":0}
        if page+1==max_pages:raise EvidenceBlocked("fill_pagination_limit")
        token=rows[-1].get("id")
        if not isinstance(token,str) or not token:raise EvidenceBlocked("missing_page_token")
    raise EvidenceBlocked("fill_pagination_limit")

def main():
    keys=("ALPACA_INTRADAY_API_KEY","ALPACA_INTRADAY_API_SECRET","ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID")
    if not all(os.getenv(k) for k in keys):
        print(json.dumps({"status":"BLOCKED","reason":"missing_paper_credentials","execution_enabled":False}))
        return 3
    now=datetime.now(timezone.utc)
    try:
        result=inspect(get=lambda path:api(PAPER,path),
            expected_account_id=os.environ["ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID"],
            after=(now-timedelta(days=7)).isoformat(),until=now.isoformat())
        print(json.dumps(result,sort_keys=True))
        return 0
    except Exception as exc:
        # Never leak broker exception strings, IDs, URLs, or credentials.
        print(json.dumps({"status":"BLOCKED","reason":str(exc) if isinstance(exc,EvidenceBlocked) else "unexpected_broker_failure","execution_enabled":False,"broker_writes":0},sort_keys=True))
        return 3
if __name__=="__main__":sys.exit(main())
