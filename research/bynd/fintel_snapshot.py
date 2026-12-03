#!/usr/bin/env python3
"""BYND read-only Fintel snapshot. Preserve provider dates and missing values."""
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from fintel_access_check import PATHS

def fetch(path, key):
    request=urllib.request.Request("https://api.fintel.io"+path,headers={
        "X-API-KEY":key,"Accept":"application/json","User-Agent":"bynd-research-readonly/1.0"})
    try:
        with urllib.request.urlopen(request,timeout=15) as response:
            return response.status,json.loads(response.read(250000))
    except urllib.error.HTTPError as exc:
        return exc.code,None
    except (urllib.error.URLError,TimeoutError,ValueError,UnicodeDecodeError):
        return None,None

def select(payload, fields):
    if not isinstance(payload,dict):
        return {}
    return {name:payload.get(name) for name in fields}

def normalize(raw, observed):
    def section(name):
        status,body=raw.get(name,(None,None))
        return status,body.get("data") if isinstance(body,dict) else None,body.get("meta",{}) if isinstance(body,dict) else {}
    ps,p,pm=section("last_price")
    bs,b,bm=section("borrow_rate")
    vs,v,vm=section("short_volume")
    fs,f,fm=section("fails_to_deliver")
    hs,h,hm=section("short_borrow_history")
    ss,_,_=section("short_interest")
    borrow=b[0] if isinstance(b,list) and b else {}
    short=v[0] if isinstance(v,list) and v else {}
    fails=f[0] if isinstance(f,list) and f else {}
    return {
        "symbol":"BYND","retrieved_at_utc":observed,"mode":"read_only_research",
        "provider":"Fintel","short_interest_access_status":ss,
        "price":{"http_status":ps,**select(p,["last_price","as_of","source","session","last_eod_close","last_eod_close_date","is_eod_fallback","daily_volume","average_daily_volume","previous_close","change_pct"]),"meta_freshness_status":pm.get("freshness_status")},
        "borrow":{"http_status":bs,**select(borrow,["asOf","sharesAvailable","shares_available_to_borrow","feeRate","borrow_fee_rate_percent","rebateRate"]),"inventory_scope":bm.get("inventory_scope"),"is_market_wide":bm.get("is_market_wide"),"coverage_note":bm.get("coverage_note")},
        "short_volume":{"http_status":vs,**select(short,["date","market_date","shortVolume","totalVolume","short_volume_shares","total_volume_shares","usable_as_raw_share_counts","share_count_status"]),"as_of":vm.get("as_of"),"coverage_note":vm.get("coverage_note")},
        "fails_to_deliver":{"http_status":fs,**select(fails,["settlement_date","fail_quantity_shares","fail_price_usd"]),"publication_date":fm.get("publication_date"),"as_of":fm.get("as_of")},
        "borrow_history":{"http_status":hs,"as_of":hm.get("as_of"),"rate_observations":len(h.get("rates",[])) if isinstance(h,dict) else None,"availability_observations":len(h.get("availability",[])) if isinstance(h,dict) else None},
        "interpretation":{"short_squeeze_confirmed":False,"note":"No confirmed squeeze inference. Borrow inventory may be provider-scoped; short-sale volume is not short interest. Fintel last price may be EOD fallback."}
    }

def main():
    key=os.environ.get("FINTEL_API_KEY")
    if not key:
        raise SystemExit("Missing FINTEL_API_KEY")
    names=("last_price","borrow_rate","short_volume","fails_to_deliver","short_borrow_history","short_interest")
    raw={name:fetch(PATHS[name],key) for name in names}
    snapshot=normalize(raw,datetime.now(timezone.utc).isoformat())
    folder=Path("research/bynd/results");folder.mkdir(parents=True,exist_ok=True)
    (folder/"fintel_snapshot.json").write_text(json.dumps(snapshot,indent=2))
    print("BYND Fintel snapshot saved. Research-only; source timestamps preserved.")
    for name in names:
        print(name,raw[name][0])

if __name__=="__main__":
    main()
