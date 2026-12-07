"""Bounded GET-only Alpaca PAPER fill activity coverage diagnostic.

No claim of lifetime completeness. Does not log account identifiers or activity contents.
"""
import json
import os
import sys
import urllib.request
import urllib.error
from urllib.parse import urlencode, urlsplit, parse_qs

BASE="https://paper-api.alpaca.markets"
def scan(get,max_pages=3,page_size=100):
    if not 1<=max_pages<=10 or not 1<=page_size<=100:raise ValueError("invalid_bounds")
    cursor=None
    seen=set()
    pages=0
    count=0
    terminal=False
    mapped=0
    for _ in range(max_pages):
        params={"activity_types":"FILL","direction":"desc","page_size":str(page_size)}
        if cursor:params["page_token"]=cursor
        url=BASE+"/v2/account/activities?"+urlencode(params)
        page=get(url)
        if not isinstance(page,list) or len(page)>page_size:raise ValueError("invalid_page")
        pages+=1
        if not page:
            terminal=True
            break
        for record in page:
            if not isinstance(record,dict) or not isinstance(record.get("id"),str) or not record["id"]:
                raise ValueError("missing_activity_id")
            if record["id"] in seen:raise ValueError("duplicate_or_replayed_activity")
            seen.add(record["id"])
            # This is field presence only, NOT validation of semantics or types.
            if all(k in record for k in ("order_id","symbol","side","qty","price","transaction_time")):
                mapped+=1
        count+=len(page)
        next_cursor=page[-1]["id"]
        if next_cursor==cursor:raise ValueError("stalled_cursor")
        cursor=next_cursor
        if len(page)<page_size:
            terminal=True
            break
    return {"status":"PAPER_ACTIVITY_BOUNDED_COVERAGE_UNCERTIFIED",
        "pages_requested":pages,"fill_activities_seen":count,
        "required_fields_present_count":mapped,
        "bounded_pagination_terminated":terminal,
        "page_limit_reached":not terminal,
        "lifetime_history_complete":False,
        "activity_semantics_verified":False,
        "broker_writes":0,"database_writes":0,
        "entry_permitted":False,"execution_enabled":False}

def main():
    key=os.environ["ALPACA_INTRADAY_API_KEY"]
    secret=os.environ["ALPACA_INTRADAY_API_SECRET"]
    if not key or not secret or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        raise ValueError("safety_requirements")
    def get(url):
        p=urlsplit(url)
        if p.scheme!="https" or p.netloc!="paper-api.alpaca.markets" or p.path!="/v2/account/activities":
            raise ValueError("invalid_endpoint")
        req=urllib.request.Request(url,headers={"APCA-API-KEY-ID":key,
            "APCA-API-SECRET-KEY":secret,"Accept":"application/json"},method="GET")
        with urllib.request.urlopen(req,timeout=15) as response:
            if response.status!=200:raise ValueError("unexpected_status")
            return json.load(response)
    print(json.dumps(scan(get),sort_keys=True))
if __name__=="__main__":
    try:main()
    except (ValueError,KeyError,urllib.error.URLError,TimeoutError) as exc:
        print("PAPER_ACTIVITY_COVERAGE_BLOCKED:",type(exc).__name__)
        sys.exit(1)
