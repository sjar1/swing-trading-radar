"""Controlled Alpaca PAPER bracket-order test. Never accesses live trading.
Manual-only: --execute is required to submit a real paper order.
The default is a read-only validation and preview.
"""
import argparse
import json
import math
from datetime import datetime, timezone
from alpaca_paper import request, trade_plan, MAX_TRADE_RISK, MAX_OPEN_POSITIONS

def preview_gtc_pilot(symbol, clock, account, positions, orders, *, fixed_risk=None):
    """Read-only preview of one share using the production entry sizing formula."""
    import os
    from urllib.request import Request, urlopen
    from alpaca_paper import (
        MAX_TOTAL_OPEN_RISK, NEW_ENTRY_REWARD_RISK, conservative_open_risk,
        verified_current_bracket_stops,
    )

    excluded = os.environ.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID", "").strip()
    if not excluded or not account.get("id") or excluded in (account["id"], account.get("account_number")):
        raise SystemExit("PAPER account isolation could not be verified")
    if not clock.get("is_open") or account.get("status") != "ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"):
        raise SystemExit("PAPER account or market is unavailable")
    if len(orders) >= 500:
        raise SystemExit("Open order list may be incomplete")
    if any(p.get("symbol") == symbol for p in positions) or any(o.get("symbol") == symbol for o in orders):
        raise SystemExit("Test symbol is already held or has an open order")
    occupied = {p["symbol"] for p in positions} | {o["symbol"] for o in orders if o.get("side") == "buy"}
    if len(occupied) >= MAX_OPEN_POSITIONS:
        raise SystemExit("Position cap reached")

    headers = {"APCA-API-KEY-ID": os.environ["ALPACA_API_KEY"],
               "APCA-API-SECRET-KEY": os.environ["ALPACA_API_SECRET"]}
    quote_url = f"https://data.alpaca.markets/v2/stocks/{symbol}/quotes/latest?feed=iex"
    with urlopen(Request(quote_url, headers=headers), timeout=10) as response:
        quote = json.load(response)["quote"]
    as_of = datetime.fromisoformat(quote["t"].replace("Z", "+00:00"))
    price = float(quote["ap"])
    bid = float(quote["bp"])
    if not (math.isfinite(price) and math.isfinite(bid) and 0 < bid <= price
            and 0 <= (datetime.now(timezone.utc) - as_of).total_seconds() <= 60):
        raise SystemExit("No fresh valid IEX bid and ask")

    equity = float(account["equity"])
    cash = min(float(account["cash"]), float(account["buying_power"]))
    plan = trade_plan({"price": price, "stop_reference": round(price * 0.98, 2)}, equity, cash)
    if not plan or NEW_ENTRY_REWARD_RISK != 3.0 or plan["stop"] >= bid:
        raise SystemExit("PAPER pilot stop or 3:1 plan failed validation")
    risk = round(plan["limit"] - plan["stop"], 2)
    if fixed_risk is not None:
        risk = fixed_risk
    history = request("GET", "/v2/orders?status=all&limit=500&nested=true&direction=desc")
    if len(history) >= 500:
        raise SystemExit("Order history may be incomplete")
    verified_stops = verified_current_bracket_stops(positions, orders, history)
    ledger = conservative_open_risk(positions, orders, equity, verified_stops)
    coverage_sources = {"broker_visible_full_quantity_stop", "broker_verified_linked_oco_stop",
                        "broker_verified_linked_held_bracket_stop"}
    if any(row["source"] not in coverage_sources for row in ledger["positions"]):
        raise SystemExit("Existing protection or working entries need review")
    if (not 0 < risk <= min(5, equity * MAX_TRADE_RISK)
            or ledger["total"] + risk > equity * MAX_TOTAL_OPEN_RISK):
        raise SystemExit("Pilot would exceed a PAPER risk cap")
    evidence = {
        "symbol": symbol, "quantity": 1, "limit": plan["limit"], "stop": plan["stop"],
        "take_profit": plan["target"], "planned_stop_risk": risk,
        "quote_timestamp": quote["t"], "bid": bid, "ask": price,
        "position_slots_occupied": len(occupied),
    }
    print("READ_ONLY_GTC_PILOT " + json.dumps(evidence))
    return evidence


def main():
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--execute",action="store_true")
    mode.add_argument("--preview-gtc",action="store_true")
    parser.add_argument("--symbol",default="F")
    args=parser.parse_args()
    symbol=args.symbol.upper().strip()
    if symbol not in ("F","SPY","QQQ"):
        raise SystemExit("Only F, SPY or QQQ permitted for controlled execution test")
    clock=request("GET","/v2/clock")
    account=request("GET","/v2/account")
    positions=request("GET","/v2/positions")
    orders=request("GET","/v2/orders?status=open&limit=500&nested=true")
    print("PAPER endpoint verified; market open:",bool(clock.get("is_open")))
    print("Account status:",account.get("status"),"existing positions:",len(positions),"open orders:",len(orders))
    if args.preview_gtc:
        preview_gtc_pilot(symbol, clock, account, positions, orders)
        return
    if not args.execute:
        print("DRY RUN ONLY: credentials, account, clock and positions checked; no order submitted")
        return
    if not clock.get("is_open") or account.get("status")!="ACTIVE" or account.get("trading_blocked") or account.get("account_blocked"):
        raise SystemExit("Market closed or paper account blocked; no order")
    if positions or orders:
        raise SystemExit("Execution test requires no existing positions or open orders; no order")
    # Use Alpaca's paper market data snapshot for a fresh test reference price.
    import os
    from urllib.parse import urlencode
    from urllib.request import Request,urlopen
    url="https://data.alpaca.markets/v2/stocks/"+symbol+"/snapshot?"+urlencode({"feed":"iex"})
    headers={"APCA-API-KEY-ID":os.environ["ALPACA_API_KEY"],"APCA-API-SECRET-KEY":os.environ["ALPACA_API_SECRET"]}
    with urlopen(Request(url,headers=headers),timeout=25) as resp: snap=json.load(resp)
    trade=snap.get("latestTrade") or {}
    ts=trade.get("t")
    if not ts or abs((datetime.now(timezone.utc)-datetime.fromisoformat(ts.replace("Z","+00:00"))).total_seconds())>120:
        raise SystemExit("No fresh IEX trade; no order")
    price=float(trade["p"])
    if not math.isfinite(price) or price<=0:raise SystemExit("Invalid price")
    # Bracket buy limit 1% above reference, stop 2% below reference, target 3R.
    limit=round(price*1.01,2)
    stop=round(price*0.98,2)
    if stop<=0 or limit<=stop:raise SystemExit("Invalid stop/limit")
    equity=float(account["equity"])
    cash=min(float(account["cash"]),float(account["buying_power"]))
    # Test-only allocation: at most $750 notional and $5 planned stop loss.
    qty=math.floor(min(750/limit,5/(limit-stop),equity*MAX_TRADE_RISK/(limit-stop),cash/limit))
    if qty<1:raise SystemExit("Test risk/notional caps cannot safely buy one share; no order")
    target=round(limit+3*(limit-stop),2)
    order={"symbol":symbol,"qty":str(qty),"side":"buy","type":"limit",
           "time_in_force":"day","limit_price":str(limit),"order_class":"bracket",
           "take_profit":{"limit_price":str(target)},
           "stop_loss":{"stop_price":str(stop)},
           "client_order_id":"radar-test-"+datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")}
    result=request("POST","/v2/orders",order)
    print("PAPER TEST ORDER SUBMITTED:",json.dumps({"symbol":symbol,"qty":qty,"limit":limit,"stop":stop,"target":target,"order_id":result.get("id"),"status":result.get("status")}))
    print("A submitted limit order may remain open or unfilled. Check Alpaca PAPER orders and positions.")

if __name__=="__main__":main()
