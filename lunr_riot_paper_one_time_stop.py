"""Single-symbol, one-time Alpaca PAPER protective stops. Manual dispatch only."""
import json, os, ssl, sys
from decimal import Decimal, InvalidOperation
from urllib.request import Request, build_opener, HTTPSHandler, HTTPRedirectHandler
from urllib.error import HTTPError
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked

HOST="https://paper-api.alpaca.markets"
PLANS={
 "LUNR":{"qty":Decimal("30"),"entry":Decimal("11.42"),"stop":Decimal("8.99"),"reference":Decimal("11.395"),"token":"SELL_30_LUNR_STOP_8.99","client_id":"lunr-30-stop-899-20261201-once"},
 "RIOT":{"qty":Decimal("21"),"entry":Decimal("19.889524"),"stop":Decimal("16.72"),"reference":Decimal("19.965"),"token":"SELL_21_RIOT_STOP_16.72","client_id":"riot-21-stop-1672-20261201-once"}
}
class NoRedirect(HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl): raise PaperReadOnlyBlocked("redirect_forbidden")
def dec(v):
 try: d=Decimal(str(v))
 except (ValueError,TypeError,InvalidOperation): raise PaperReadOnlyBlocked("invalid_broker_number") from None
 if not d.is_finite(): raise PaperReadOnlyBlocked("invalid_broker_number")
 return d
def preflight(env,transport,symbol):
 if symbol not in PLANS: raise PaperReadOnlyBlocked("unknown_symbol")
 plan=PLANS[symbol]
 if env.get("INTRADAY_PAPER_ORDERS")!="0" or env.get("PAPER_STOP_AUTHORIZATION")!=plan["token"]:
  raise PaperReadOnlyBlocked("exact_authorization_missing")
 expected=env.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","").strip()
 if not expected: raise PaperReadOnlyBlocked("expected_intraday_identity_missing")
 account=fetch_paper_evidence("/v2/account",transport=transport)
 if not isinstance(account,dict) or not account.get("id") or expected in (account.get("id"),account.get("account_number")):
  raise PaperReadOnlyBlocked("swing_account_identity_invalid")
 if account.get("status")!="ACTIVE" or account.get("trading_blocked") is not False or account.get("account_blocked") is not False:
  raise PaperReadOnlyBlocked("account_not_active")
 positions=fetch_paper_evidence("/v2/positions",transport=transport)
 if not isinstance(positions,list): raise PaperReadOnlyBlocked("positions_invalid")
 matches=[p for p in positions if isinstance(p,dict) and p.get("symbol")==symbol]
 if len(matches)!=1: raise PaperReadOnlyBlocked("position_not_unique")
 p=matches[0]
 if dec(p.get("qty"))!=plan["qty"] or dec(p.get("qty_available"))!=plan["qty"]:
  raise PaperReadOnlyBlocked("position_quantity_or_availability_changed")
 if abs(dec(p.get("avg_entry_price"))-plan["entry"])>Decimal("0.005"):
  raise PaperReadOnlyBlocked("entry_price_changed")
 price=dec(p.get("current_price"))
 if price<=plan["stop"] or abs(price-plan["reference"])/plan["reference"]>Decimal("0.02"):
  raise PaperReadOnlyBlocked("market_price_changed_or_stop_invalid")
 entry_risk=(plan["entry"]-plan["stop"])*plan["qty"]
 if entry_risk>Decimal("74.17"): raise PaperReadOnlyBlocked("risk_budget_exceeded")
 open_orders=fetch_paper_evidence("/v2/orders",{"status":"open","limit":500,"nested":"true"},transport)
 if not isinstance(open_orders,list) or len(open_orders)>=500: raise PaperReadOnlyBlocked("open_orders_incomplete")
 for order in open_orders:
  if not isinstance(order,dict):raise PaperReadOnlyBlocked("invalid_open_order")
  for item in [order,*(order.get("legs") or [])]:
   if isinstance(item,dict) and item.get("symbol")==symbol and item.get("side")=="sell":
    raise PaperReadOnlyBlocked("existing_sell_order_or_leg")
   if isinstance(item,dict) and item.get("client_order_id")==plan["client_id"]:
    raise PaperReadOnlyBlocked("duplicate_order")
 history=fetch_paper_evidence("/v2/orders",{"status":"all","limit":500,"nested":"true"},transport)
 if not isinstance(history,list) or len(history)>=500: raise PaperReadOnlyBlocked("history_incomplete")
 if any(isinstance(o,dict) and o.get("client_order_id")==plan["client_id"] for o in history):
  raise PaperReadOnlyBlocked("previous_submission_exists")
 return plan
def submit(env=None,transport_factory=make_authenticated_paper_transport,sender=None):
 env=os.environ if env is None else env
 symbol=env.get("PAPER_STOP_SYMBOL","")
 key,secret=env.get("APCA_API_KEY_ID"),env.get("APCA_API_SECRET_KEY")
 transport=transport_factory(key,secret)
 plan=preflight(env,transport,symbol)
 if sender is None:
  opener=build_opener(HTTPSHandler(context=ssl.create_default_context()),NoRedirect())
  def sender(payload):
   req=Request(HOST+"/v2/orders",data=json.dumps(payload).encode(),method="POST",
     headers={"APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,"Content-Type":"application/json","Accept":"application/json"})
   try:
    with opener.open(req,timeout=10) as response:
     if response.status not in (200,201):raise PaperReadOnlyBlocked("unexpected_submission_status")
     return json.loads(response.read(100000))
   except HTTPError:raise PaperReadOnlyBlocked("broker_rejected_order") from None
   except PaperReadOnlyBlocked:raise
   except Exception:raise PaperReadOnlyBlocked("submission_status_unknown_check_broker") from None
 payload={"symbol":symbol,"qty":str(plan["qty"]),"side":"sell","type":"stop",
  "stop_price":str(plan["stop"]),"time_in_force":"gtc","extended_hours":False,
  "client_order_id":plan["client_id"]}
 result=sender(payload)
 if not isinstance(result,dict) or result.get("client_order_id")!=plan["client_id"] or result.get("symbol")!=symbol or result.get("side")!="sell":
  raise PaperReadOnlyBlocked("broker_response_unverified")
 return result.get("status","unknown")
if __name__=="__main__":
 try:
  symbol=os.environ.get("PAPER_STOP_SYMBOL","")
  status=submit()
  print("PAPER",symbol,"stop broker acknowledged; status:",status)
  print("Verify PAPER Orders before considering any retry.")
 except Exception:
  print("PAPER stop BLOCKED or UNKNOWN. Inspect PAPER broker orders before retry; no automatic retry.")
  sys.exit(1)
