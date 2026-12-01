"""Read-only one-time stop diagnostic; NEVER sends broker orders."""
import json, os, sys
from decimal import Decimal
from intraday_alpaca_paper_authenticated_get import make_authenticated_paper_transport
from intraday_alpaca_paper_readonly import fetch_paper_evidence, PaperReadOnlyBlocked
from lunr_riot_paper_one_time_stop import PLANS, preflight

def run():
    symbol=os.environ.get("PAPER_STOP_SYMBOL","").strip()
    if symbol not in PLANS: print("DIAGNOSTIC_BLOCK: unknown_symbol");return 2
    if os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        print("DIAGNOSTIC_BLOCK: paper_only_flag_missing");return 2
    key=os.environ.get("APCA_API_KEY_ID")
    secret=os.environ.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        print("DIAGNOSTIC_BLOCK: paper_credentials_missing");return 2
    transport=make_authenticated_paper_transport(key,secret)
    plan=PLANS[symbol]
    # Reconcile broker evidence FIRST, including orders across all statuses.
    try:
        account=fetch_paper_evidence("/v2/account",transport=transport)
        expected=os.environ.get("ALPACA_INTRADAY_EXPECTED_ACCOUNT_ID","").strip()
        if not isinstance(account,dict) or not account.get("id") or not expected or expected in (account.get("id"),account.get("account_number")):
            raise PaperReadOnlyBlocked("swing_paper_identity_unverified")
        all_orders=fetch_paper_evidence("/v2/orders",{"status":"all","limit":500,"nested":"true"},transport)
        if not isinstance(all_orders,list) or len(all_orders)>=500:
            raise PaperReadOnlyBlocked("order_history_incomplete")
        matching=[o for o in all_orders if isinstance(o,dict) and o.get("client_order_id")==plan["client_id"]]
        print("Symbol:",symbol)
        print("Authorized client order ID:",plan["client_id"])
        if matching:
            for o in matching:
                print("BROKER_ORDER_FOUND status:",o.get("status"),"qty:",o.get("qty"),"stop:",o.get("stop_price"),"side:",o.get("side"))
            print("Do not submit again; inspect PAPER Orders.")
            return 0
        open_orders=fetch_paper_evidence("/v2/orders",{"status":"open","limit":500,"nested":"true"},transport)
        if not isinstance(open_orders,list) or len(open_orders)>=500:
            raise PaperReadOnlyBlocked("open_orders_incomplete")
        symbol_sells=[o for o in open_orders if isinstance(o,dict) and ((o.get("symbol")==symbol and o.get("side")=="sell") or any(isinstance(leg,dict) and leg.get("symbol")==symbol and leg.get("side")=="sell" for leg in (o.get("legs") or [])))]
        print("Open sell orders or legs for",symbol,":",len(symbol_sells))
        if symbol_sells:
            for o in symbol_sells: print("EXISTING_SELL status:",o.get("status"),"type:",o.get("type"),"qty:",o.get("qty"),"filled_qty:",o.get("filled_qty"),"limit_price:",o.get("limit_price"),"stop:",o.get("stop_price"),"order_class:",o.get("order_class"),"time_in_force:",o.get("time_in_force"),"client_order_id:",o.get("client_order_id"),"created_at:",o.get("created_at"),"legs:",[{"symbol":leg.get("symbol"),"side":leg.get("side"),"type":leg.get("type"),"status":leg.get("status"),"qty":leg.get("qty"),"limit_price":leg.get("limit_price"),"stop_price":leg.get("stop_price")} for leg in (o.get("legs") or []) if isinstance(leg,dict)])
            print("Do not submit again; review broker orders.")
            return 0
        positions=fetch_paper_evidence("/v2/positions",transport=transport)
        matching_positions=[p for p in positions if isinstance(p,dict) and p.get("symbol")==symbol] if isinstance(positions,list) else []
        if len(matching_positions)==1:
            p=matching_positions[0]
            print("Position quantity:",p.get("qty"),"available:",p.get("qty_available"),"entry:",p.get("avg_entry_price"),"broker price:",p.get("current_price"))
        else:
            print("Position absent, duplicated, or inventory invalid")
        # Run EXACT existing guarded preflight, without the submit() method.
        try:
            preflight(os.environ,transport,symbol)
            print("PREFLIGHT_PASSED; NO ORDER SUBMITTED. Verify live broker state before any future submission.")
        except PaperReadOnlyBlocked as exc:
            print("PREFLIGHT_BLOCKED:",str(exc))
        return 0
    except PaperReadOnlyBlocked as exc:
        print("DIAGNOSTIC_BLOCK:",str(exc))
        return 2
    except Exception:
        print("DIAGNOSTIC_BLOCK: broker_read_failed")
        return 2

if __name__=="__main__":
    sys.exit(run())
