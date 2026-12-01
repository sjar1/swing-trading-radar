"""Credentialed GET-only PAPER snapshot vs disposable PostgreSQL fill ledger.

No production database connection; no broker writes. Comparison is never certification.
"""
import json
import os
import sys
import urllib.request
import urllib.error
from decimal import Decimal, InvalidOperation
import psycopg
from intraday_alpaca_paper_readonly_adapter import fetch_paper_snapshot, SnapshotBlocked

BASE="https://paper-api.alpaca.markets"
def main():
    if os.environ.get("INTRADAY_FILL_TEST_DISPOSABLE")!="YES" or os.environ.get("INTRADAY_PAPER_ORDERS")!="0":
        raise ValueError("safety_flags_required")
    db=os.environ["INTRADAY_FILL_TEST_DATABASE_URL"]
    if "@localhost:" not in db: raise ValueError("disposable_database_required")
    key=os.environ["ALPACA_INTRADAY_API_KEY"]
    secret=os.environ["ALPACA_INTRADAY_API_SECRET"]
    if not key or not secret:raise ValueError("paper_credentials_missing")
    def get(url):
        if not url.startswith(BASE+"/v2/"):raise SnapshotBlocked("paper_get_only")
        req=urllib.request.Request(url,headers={
            "APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret,
            "Accept":"application/json"},method="GET")
        with urllib.request.urlopen(req,timeout=15) as response:
            if response.status!=200:raise SnapshotBlocked("http_status")
            return json.load(response)
    account=get(BASE+"/v2/account")
    if not isinstance(account,dict) or not isinstance(account.get("id"),str) or not account["id"]:
        raise SnapshotBlocked("account_identity_missing")
    snapshot=fetch_paper_snapshot(get)
    # Refuse to guess how broker activity IDs, quantities and side map to ledger rows.
    # The live comparison is currently meaningful only for an empty activity set.
    if snapshot["activities"]:
        print(json.dumps({"status":"BLOCKED_ACTIVITY_MAPPING_NOT_CERTIFIED",
            "broker_fill_count":len(snapshot["activities"]),
            "execution_enabled":False,"entry_permitted":False,
            "broker_writes":0,"production_database_writes":0}))
        return 1
    with psycopg.connect(db,connect_timeout=5) as conn:
        with conn.cursor() as c:
            c.execute("""CREATE SCHEMA IF NOT EXISTS intraday_paper""")
            c.execute("""CREATE TABLE IF NOT EXISTS intraday_paper.broker_fills_disposable
                (account_id text NOT NULL,fill_id text NOT NULL,
                order_id text NOT NULL,symbol text NOT NULL,side text NOT NULL,
                quantity numeric(24,8) NOT NULL,filled_at timestamptz NOT NULL,
                PRIMARY KEY(account_id,fill_id))""")
            conn.commit()
            c.execute("SET TRANSACTION READ ONLY")
            c.execute("SELECT count(*) FROM intraday_paper.broker_fills_disposable WHERE account_id=%s",(account["id"],))
            ledger_count=c.fetchone()[0]
    print(json.dumps({"status":"LIVE_PAPER_EMPTY_ACTIVITY_COMPARISON_UNCERTIFIED",
        "account_identity_present":True,
        "broker_positions_count":len(snapshot["positions"]),
        "broker_fill_count":0,"disposable_ledger_fill_count":ledger_count,
        "empty_fill_counts_match":ledger_count==0,
        "broker_lifetime_history_verified":False,
        "activity_field_mapping_verified":False,
        "independent_reconciliation_verified":False,
        "entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"production_database_writes":0},sort_keys=True))
    return 0 if ledger_count==0 else 1
if __name__=="__main__":
    try:sys.exit(main())
    except (SnapshotBlocked,ValueError,KeyError,urllib.error.URLError,psycopg.Error,TimeoutError) as exc:
        print("LIVE_PAPER_DISPOSABLE_COMPARISON_BLOCKED:",type(exc).__name__)
        sys.exit(1)
