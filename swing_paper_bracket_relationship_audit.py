"""Read-only Alpaca PAPER bracket relationship audit for LUNR and RIOT."""
import os,sys
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence,PaperReadOnlyBlocked
SYMBOLS=("LUNR","RIOT")
def run():
 if os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise PaperReadOnlyBlocked("paper_only_flag_missing")
 key=os.environ.get("APCA_API_KEY_ID");secret=os.environ.get("APCA_API_SECRET_KEY")
 expected=os.environ.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","").strip()
 if not key or not secret or not expected:raise PaperReadOnlyBlocked("credentials_or_identity_missing")
 t=make_authenticated_paper_transport(key,secret)
 acct=fetch_paper_evidence("/v2/account",transport=t)
 if not isinstance(acct,dict) or not acct.get("id") or expected in (acct.get("id"),acct.get("account_number")):raise PaperReadOnlyBlocked("swing_paper_identity_unverified")
 positions=fetch_paper_evidence("/v2/positions",transport=t)
 if not isinstance(positions,list):raise PaperReadOnlyBlocked("positions_invalid")
 for p in positions:
  if isinstance(p,dict) and p.get("symbol") in SYMBOLS:
   print("POSITION",p.get("symbol"),"qty",p.get("qty"),"available",p.get("qty_available"),"entry",p.get("avg_entry_price"),"price",p.get("current_price"))
 # All-status orders nested: bracket parent/child relationships can differ between endpoints.
 orders=fetch_paper_evidence("/v2/orders",{"status":"all","limit":500,"nested":"true"},t)
 if not isinstance(orders,list) or len(orders)>=500:raise PaperReadOnlyBlocked("order_history_not_complete")
 def show(o,kind):
  print(kind,"symbol",o.get("symbol"),"side",o.get("side"),"status",o.get("status"),"type",o.get("type"),"order_class",o.get("order_class"),"qty",o.get("qty"),"filled_qty",o.get("filled_qty"),"limit",o.get("limit_price"),"stop",o.get("stop_price"),"tif",o.get("time_in_force"),"id",o.get("id"),"client_id",o.get("client_order_id"),"replaced_by",o.get("replaced_by"),"replaces",o.get("replaces"),"created_at",o.get("created_at"))
 for symbol in SYMBOLS:
  relevant=[o for o in orders if isinstance(o,dict) and (o.get("symbol")==symbol or any(isinstance(leg,dict) and leg.get("symbol")==symbol for leg in (o.get("legs") or [])))]
  print("ORDER_COUNT",symbol,len(relevant))
  for o in relevant:
   show(o,"ORDER")
   for leg in o.get("legs") or []:
    if isinstance(leg,dict):show(leg,"LEG")
  if not relevant:print("NO_ORDERS_IN_RETURNED_HISTORY",symbol)
 print("READ_ONLY_COMPLETE no orders submitted or changed")
if __name__=="__main__":
 try:run()
 except PaperReadOnlyBlocked as e:print("AUDIT_BLOCKED",str(e));sys.exit(1)
 except Exception:print("AUDIT_BLOCKED unexpected_read_error");sys.exit(1)
