"""Read-only overnight Alpaca PAPER stop persistence audit."""
import os,sys
from datetime import datetime,timezone
from decimal import Decimal,InvalidOperation
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence,PaperReadOnlyBlocked
ACTIVE={"new","accepted","partially_filled","held","pending_new","accepted_for_bidding"}
STOP={"stop","stop_limit","trailing_stop"}
def dec(x):
 try: d=Decimal(str(x))
 except (TypeError,ValueError,InvalidOperation):raise PaperReadOnlyBlocked("invalid_quantity") from None
 if not d.is_finite() or d<0:raise PaperReadOnlyBlocked("invalid_quantity")
 return d
def run():
 if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("SWING_OVERNIGHT_AUDIT")!="YES":raise PaperReadOnlyBlocked("read_only_gate_missing")
 expected=os.getenv("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","").strip()
 if not expected:raise PaperReadOnlyBlocked("identity_reference_missing")
 t=make_authenticated_paper_transport(os.getenv("APCA_API_KEY_ID"),os.getenv("APCA_API_SECRET_KEY"))
 account=fetch_paper_evidence("/v2/account",transport=t)
 if not isinstance(account,dict) or not account.get("id") or expected in (account.get("id"),account.get("account_number")):raise PaperReadOnlyBlocked("swing_paper_identity_unverified")
 positions=fetch_paper_evidence("/v2/positions",transport=t)
 orders=fetch_paper_evidence("/v2/orders",{"status":"all","limit":500,"nested":"true"},t)
 if not isinstance(positions,list) or not isinstance(orders,list) or len(orders)>=500:raise PaperReadOnlyBlocked("broker_inventory_incomplete")
 held={}
 for p in positions:
  if not isinstance(p,dict) or not isinstance(p.get("symbol"),str) or p["symbol"] in held:raise PaperReadOnlyBlocked("positions_invalid")
  held[p["symbol"]]=dec(p.get("qty"))
 coverage={}
 seen=set()
 def visit(o,parent=None):
  if not isinstance(o,dict) or not o.get("id"):raise PaperReadOnlyBlocked("order_invalid")
  if o["id"] in seen:return
  seen.add(o["id"])
  sym=o.get("symbol")
  if sym not in held or held[sym]<=0 or o.get("side")!="sell" or o.get("type") not in STOP:return
  remaining=dec(o.get("qty"))-dec(o.get("filled_qty","0"))
  if remaining<0:raise PaperReadOnlyBlocked("filled_qty_exceeds_order_qty")
  status=o.get("status");tif=o.get("time_in_force")
  print("STOP",sym,"status",status,"tif",tif,"remaining",remaining,"stop_price",o.get("stop_price"),"parent_status",parent.get("status") if parent else None)
  if status in ACTIVE and remaining>0:
   coverage.setdefault(sym,[]).append((remaining,tif,status))
 for o in orders:
  if not isinstance(o,dict):raise PaperReadOnlyBlocked("order_invalid")
  visit(o)
  legs=o.get("legs") or []
  if not isinstance(legs,list):raise PaperReadOnlyBlocked("order_legs_invalid")
  for leg in legs:visit(leg,o)
 print("CHECKED_AT",datetime.now(timezone.utc).isoformat(),"READ_ONLY")
 flagged=False
 for sym,qty in sorted(held.items()):
  if qty==0:continue
  entries=coverage.get(sym,[])
  total=sum((x[0] for x in entries),Decimal(0))
  durable=sum((x[0] for x in entries if x[1]=="gtc"),Decimal(0))
  status="GTC_VISIBLE_FULL" if durable==qty and total==qty else "DAY_OR_OTHER_DURATION" if total==qty else "NO_OR_PARTIAL_STOP" if total<qty else "OVERLAPPING_STOPS"
  print("POSITION",sym,"held",qty,"active_or_held_stop_qty",total,"gtc_stop_qty",durable,"overnight_status",status)
  if status!="GTC_VISIBLE_FULL":flagged=True
 if flagged:
  print("OVERNIGHT_ALERT: review Alpaca PAPER orders; Day and held legs are not verified durable overnight")
  return 2
 print("Visible GTC quantity coverage matched; no guarantee of trigger, fill or future persistence")
 return 0
if __name__=="__main__":
 try:sys.exit(run())
 except PaperReadOnlyBlocked as e:print("AUDIT_BLOCKED",str(e));sys.exit(1)
 except Exception:print("AUDIT_BLOCKED unexpected_read_failure");sys.exit(1)
