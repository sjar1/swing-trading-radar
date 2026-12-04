#!/usr/bin/env python3
"""Assess BYND Fintel data quality without asserting a squeeze or placing orders."""
import json
from datetime import datetime, timezone, time
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT=Path("research/bynd/results")
def parse_date(value):
    if not isinstance(value,str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z","+00:00")).astimezone(timezone.utc)
    except (ValueError,OverflowError):
        try:
            return datetime.fromisoformat(value[:10]+"T00:00:00+00:00")
        except (ValueError,OverflowError):
            return None

def age_hours(value,now):
    stamp=parse_date(value)
    return round(max(0,(now-stamp).total_seconds()/3600),2) if stamp else None

def assess(snap,now=None):
    now=now or datetime.now(timezone.utc)
    et=now.astimezone(ZoneInfo("America/New_York"))
    market_open=et.weekday()<5 and time(9,30)<=et.time()<time(16,0)
    fields=[
        ("price","as_of",2),
        ("borrow","asOf",36),
        ("short_volume","date",72),
        ("fails_to_deliver","settlement_date",24*30)
    ]
    checks=[]
    for section,key,threshold in fields:
        record=snap.get(section) or {}
        age=age_hours(record.get(key),now)
        status="missing_timestamp" if age is None else "previous_session_or_delayed" if section=="price" and not market_open and age>threshold else "stale" if age>threshold else "within_threshold"
        checks.append({"dataset":section,"source_timestamp":record.get(key),"age_hours":age,
                       "freshness_threshold_hours":threshold,"status":status})
    return {"symbol":"BYND","evaluated_at_utc":now.isoformat(),"research_only":True,
            "squeeze_status":"UNVERIFIED","us_regular_session_open":market_open,
            "short_interest_status":"restricted" if snap.get("short_interest_access_status")==403 else "not_validated",
            "checks":checks,
            "warnings":[c["dataset"]+": "+c["status"] for c in checks if c["status"]!="within_threshold"],
            "notes":["Freshness thresholds are conservative research heuristics, not exchange publication SLAs.",
                     "Short-sale volume does not equal outstanding short interest.",
                     "Provider-specific borrow inventory does not represent the entire market.",
                     "No trading signals or orders are generated."]}

def main():
    snap=json.loads((ROOT/"fintel_snapshot.json").read_text())
    quality=assess(snap)
    (ROOT/"fintel_quality.json").write_text(json.dumps(quality,indent=2))
    print("BYND research data-quality check complete:",len(quality["warnings"]),"warnings; squeeze UNVERIFIED.")

if __name__=="__main__":
    main()
