#!/usr/bin/env python3
"""Append BYND research snapshots to a bounded local history, never trade."""
import json
from pathlib import Path

ROOT=Path("research/bynd/results")
MAX_POINTS=1000

def merge(history,snapshot):
    entries={x["retrieved_at_utc"]:x for x in history if isinstance(x,dict) and isinstance(x.get("retrieved_at_utc"),str)}
    record={"retrieved_at_utc":snapshot["retrieved_at_utc"],"symbol":"BYND",
            "last_price":snapshot.get("price",{}).get("last_price"),
            "price_as_of":snapshot.get("price",{}).get("as_of"),
            "borrow_shares":snapshot.get("borrow",{}).get("sharesAvailable"),
            "borrow_as_of":snapshot.get("borrow",{}).get("asOf"),
            "borrow_fee_pct":snapshot.get("borrow",{}).get("borrow_fee_rate_percent"),
            "short_volume_as_of":snapshot.get("short_volume",{}).get("date"),
            "short_interest_status":snapshot.get("short_interest_access_status")}
    entries[record["retrieved_at_utc"]]=record
    return [entries[k] for k in sorted(entries)[-MAX_POINTS:]]

def main():
    snapshot=json.loads((ROOT/"fintel_snapshot.json").read_text())
    path=ROOT/"fintel_history.json"
    try:
        history=json.loads(path.read_text()) if path.exists() else []
        if not isinstance(history,list): history=[]
    except (ValueError,OSError):
        history=[]
    result=merge(history,snapshot)
    path.write_text(json.dumps(result,indent=2))
    print("BYND research history updated:",len(result),"records; no trading actions.")

if __name__=="__main__":
    main()
