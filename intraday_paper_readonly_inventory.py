"""Read-only inventory of broker history and Supabase ledger table availability.

No reconciliation certification. No broker/database writes. Redacts account data.
"""
import json
import os
import sys
import urllib.request

from intraday_alpaca_paper_readonly_adapter import fetch_paper_snapshot

def inventory():
    key=os.environ["ALPACA_INTRADAY_API_KEY"]
    secret=os.environ["ALPACA_INTRADAY_API_SECRET"]
    url=os.environ["INTRADAY_DATABASE_URL"]
    if not key or not secret or not url:
        raise ValueError("missing_credentials")
    base="https://paper-api.alpaca.markets"
    def get(endpoint):
        if not endpoint.startswith(base+"/v2/"):
            raise ValueError("invalid_broker_endpoint")
        req=urllib.request.Request(endpoint,headers={
            "APCA-API-KEY-ID":key,"APCA-API-SECRET-KEY":secret},method="GET")
        with urllib.request.urlopen(req,timeout=15) as response:
            return json.load(response)
    account=get(base+"/v2/account")
    if not isinstance(account,dict) or not isinstance(account.get("id"),str):
        raise ValueError("account_identity_missing")
    snapshot=fetch_paper_snapshot(get)
    import psycopg
    with psycopg.connect(url,connect_timeout=10,options="-c default_transaction_read_only=on") as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT table_schema,table_name FROM information_schema.tables
                WHERE table_type='BASE TABLE' AND table_schema NOT IN
                ('pg_catalog','information_schema') ORDER BY table_schema,table_name""")
            names=[f"{schema}.{table}" for schema,table in cur.fetchall()]
    # Schema names can reveal internal structure; emit only counts and known category indicators.
    keywords=("intraday","intent","fill","execution","position","heartbeat")
    categories={word:sum(word in name.lower() for name in names) for word in keywords}
    return {"status":"READ_ONLY_INVENTORY_UNCERTIFIED",
        "broker_account_identity_present":True,
        "broker_positions_returned":len(snapshot["positions"]),
        "broker_fill_activities_returned":len(snapshot["activities"]),
        "visible_user_table_count":len(names),
        "ledger_name_category_counts":categories,
        "broker_lifetime_history_complete":False,
        "ledger_content_verified":False,
        "account_exclusivity_verified":False,
        "independent_reconciliation_verified":False,
        "entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"database_writes":0}

if __name__=="__main__":
    try: print(json.dumps(inventory(),sort_keys=True))
    except Exception as exc:
        print("READ_ONLY_INVENTORY_BLOCKED:",type(exc).__name__)
        sys.exit(1)
