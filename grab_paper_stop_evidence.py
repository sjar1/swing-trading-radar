"""Read-only Alpaca PAPER GRAB stop planning evidence. No broker writes."""
import json, math, os
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.parse import quote
from urllib.error import HTTPError, URLError

PAPER = "https://paper-api.alpaca.markets"
DATA = "https://data.alpaca.markets"

def get(base, path):
    if base not in (PAPER, DATA) or not path.startswith("/v2/") or "://" in path:
        raise ValueError("unsafe_endpoint")
    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
               "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    with urlopen(Request(base + path, headers=headers, method="GET"), timeout=20) as r:
        return json.load(r)

def finite(value):
    v = float(value)
    if not math.isfinite(v):
        raise ValueError("nonfinite")
    return v

def main():
    result = {"mode":"PAPER_READ_ONLY", "ticker":"GRAB", "orders_submitted":0,
              "orders_modified":0, "approval_required":True,
              "generated_at":datetime.now(timezone.utc).isoformat()}
    try:
        account = get(PAPER, "/v2/account")
        positions = get(PAPER, "/v2/positions")
        orders = get(PAPER, "/v2/orders?status=open&limit=500&nested=true")
        clock = get(PAPER, "/v2/clock")
        if not isinstance(positions,list) or not isinstance(orders,list) or len(orders)>=500:
            raise ValueError("incomplete_broker_data")
        matching = [p for p in positions if p.get("symbol")=="GRAB"]
        if len(matching)!=1:
            result.update(status="position_missing_or_ambiguous")
        else:
            p=matching[0]
            qty=finite(p["qty"]); entry=finite(p["avg_entry_price"]); equity=finite(account["equity"])
            if qty<=0 or qty!=int(qty) or entry<=0 or equity<=0:
                raise ValueError("invalid_position")
            sells=[o for parent in orders for o in [parent,*(parent.get("legs") or [])]
                   if o.get("symbol")=="GRAB" and o.get("side")=="sell"]
            budget=equity*.01
            min_stop=math.ceil((entry-budget/qty)*100)/100
            result.update(shares=int(qty),entry=round(entry,4),equity=round(equity,2),
                          risk_budget_dollars=round(budget,2),
                          minimum_stop_for_entry_based_1pct_risk=round(min_stop,2),
                          existing_open_sell_orders=len(sells),
                          existing_stop_orders=sum(o.get("stop_price") is not None or o.get("type") in ("stop","stop_limit","trailing_stop") for o in sells),
                          market_open=bool(clock.get("is_open")))
            if sells:
                result["status"]="existing_sell_orders_require_review"
            else:
                result["status"]="review_only_no_stop_submitted"
            try:
                q=get(DATA,"/v2/stocks/GRAB/quotes/latest?feed=iex").get("quote") or {}
                stamp=datetime.fromisoformat(q["t"].replace("Z","+00:00"))
                bid=finite(q["bp"]);ask=finite(q["ap"])
                age=(datetime.now(timezone.utc)-stamp).total_seconds()
                result.update(quote_bid=bid,quote_ask=ask,quote_timestamp=stamp.isoformat(),
                              quote_age_seconds=round(age,1),quote_fresh=bool(0<=age<=120 and bid>0 and ask>=bid))
                if result["quote_fresh"] and min_stop>=bid:
                    result["status"]="no_valid_stop_below_bid_within_entry_risk_budget"
                elif not result["quote_fresh"]:
                    result["status"]="quote_stale_review_only"
            except (HTTPError,URLError,KeyError,ValueError,TypeError,OverflowError):
                result["quote_status"]="unavailable"
    except (HTTPError,URLError,KeyError,ValueError,TypeError,OverflowError) as e:
        result.update(status="broker_evidence_unavailable",failure_type=type(e).__name__)
    print(json.dumps(result,sort_keys=True))
    print("No orders submitted or modified; stop-loss execution and gap losses are not guaranteed.")
if __name__=="__main__":
    main()
