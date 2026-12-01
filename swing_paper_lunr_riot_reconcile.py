"""Read-only PAPER position reconciliation for LUNR and RIOT; no orders."""
import json, os, sys
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal, InvalidOperation
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked

SYMBOLS=("LUNR","RIOT")
def number(value):
    try: d=Decimal(str(value))
    except (ValueError, TypeError, InvalidOperation): raise PaperReadOnlyBlocked("invalid_broker_number") from None
    if not d.is_finite(): raise PaperReadOnlyBlocked("invalid_broker_number")
    return d
def reconcile(env=None,factory=make_authenticated_paper_transport):
    env=os.environ if env is None else env
    if env.get("INTRADAY_PAPER_ORDERS")!="0" or env.get("SWING_STOP_RECONCILE")!="YES":
        raise PaperReadOnlyBlocked("not_authorized")
    expected=env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","").strip()
    if not expected: raise PaperReadOnlyBlocked("missing_expected_identity")
    transport=factory(env.get("APCA_API_KEY_ID"),env.get("APCA_API_SECRET_KEY"))
    account=fetch_paper_evidence("/v2/account",transport=transport)
    if not isinstance(account,dict) or not account.get("id") or expected in (account.get("id"),account.get("account_number")):
        raise PaperReadOnlyBlocked("swing_account_identity_invalid")
    positions=fetch_paper_evidence("/v2/positions",transport=transport)
    orders=fetch_paper_evidence("/v2/orders",{"status":"open","limit":500,"nested":"true"},transport)
    if not isinstance(positions,list) or not isinstance(orders,list) or len(orders)>=500:
        raise PaperReadOnlyBlocked("inventory_incomplete")
    result=[]
    for symbol in SYMBOLS:
        matching=[p for p in positions if isinstance(p,dict) and p.get("symbol")==symbol]
        if len(matching)>1: raise PaperReadOnlyBlocked("duplicate_position")
        if not matching:
            result.append({"symbol":symbol,"status":"NO_POSITION"})
            continue
        p=matching[0]
        row={"symbol":symbol,"status":"OPEN"}
        for key in ("qty","avg_entry_price","current_price","market_value","unrealized_pl"):
            row[key]=str(number(p.get(key)))
        stops=[]
        for o in orders:
            if not isinstance(o,dict):raise PaperReadOnlyBlocked("invalid_order")
            for item in [o,*(o.get("legs") or [])]:
                if isinstance(item,dict) and item.get("symbol")==symbol and item.get("side")=="sell" and item.get("type") in ("stop","stop_limit","trailing_stop"):
                    stops.append({"status":item.get("status"),"type":item.get("type"),
                                  "qty":item.get("qty"),"filled_qty":item.get("filled_qty"),
                                  "stop_price":item.get("stop_price")})
        row["visible_stop_orders"]=stops
        result.append(row)
    return {"checked_at":datetime.now(timezone.utc).isoformat(),"account":"SWING_PAPER","positions":result,
            "note":"Broker position current_price may be delayed. ATR14 requires separate verified market bars. No orders submitted."}
if __name__=="__main__":
    try:
        result=reconcile()
        print(json.dumps(result,indent=2))
        out=os.environ.get("SWING_RECONCILE_REPORT_PATH")
        if out:
            p=Path(out);p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    except Exception:
        print("PAPER LUNR/RIOT read-only reconciliation blocked; no orders submitted.")
        sys.exit(1)
