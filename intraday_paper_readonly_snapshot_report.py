"""GET-only Alpaca PAPER account snapshot summary. No database or order calls."""
import json
import os
import sys
import urllib.error
import urllib.request
from intraday_alpaca_paper_readonly_adapter import fetch_paper_snapshot, SnapshotBlocked

BASE="https://paper-api.alpaca.markets"
def main():
    key=os.environ.get("ALPACA_INTRADAY_API_KEY","")
    secret=os.environ.get("ALPACA_INTRADAY_API_SECRET","")
    if not key or not secret:
        raise SnapshotBlocked("dedicated_paper_credentials_missing")
    def get(url):
        if not url.startswith(BASE+"/v2/"):
            raise SnapshotBlocked("unexpected_endpoint")
        request=urllib.request.Request(url,headers={
            "APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,
            "Accept":"application/json"},method="GET")
        with urllib.request.urlopen(request,timeout=15) as response:
            if response.status!=200: raise SnapshotBlocked("unexpected_http_status")
            return json.load(response)
    account=get(BASE+"/v2/account")
    if not isinstance(account,dict) or not account.get("id"):
        raise SnapshotBlocked("account_identity_missing")
    result=fetch_paper_snapshot(get)
    # No account identifiers, symbols, holdings, raw fills or credentials in logs.
    print(json.dumps({"status":"READ_ONLY_PAPER_SNAPSHOT_UNCERTIFIED",
        "account_identity_present":True,"account_active":account.get("status")=="ACTIVE",
        "positions_count":len(result["positions"]),
        "fill_activities_retrieved":len(result["activities"]),
        "account_lifetime_history_verified":False,
        "durable_ledger_compared":False,
        "independent_reconciliation_verified":False,
        "entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"database_writes":0},sort_keys=True))
if __name__=="__main__":
    try: main()
    except (SnapshotBlocked,urllib.error.URLError,ValueError,TimeoutError) as exc:
        print("READ_ONLY_SNAPSHOT_BLOCKED:",type(exc).__name__)
        sys.exit(1)
