"""Read-only Supabase schema capability assessment, no identifiers or row data logged."""
import json
import os
import sys

KEYWORDS=("intraday","intent","execution","fill","position","heartbeat")
REQUIRED={
    "fill_identity":("fill_id","activity_id","execution_id"),
    "order_identity":("order_id","broker_order_id"),
    "symbol":("symbol","ticker"),
    "side":("side",),
    "quantity":("qty","quantity","filled_qty"),
    "account_identity":("account_id","broker_account_id"),
}

def assess(rows):
    # rows: schema, table, column; do not reveal actual schema names
    grouped={}
    for schema,table,column in rows:
        if not all(isinstance(x,str) for x in (schema,table,column)):
            raise ValueError("invalid_metadata")
        if any(k in table.lower() for k in KEYWORDS):
            grouped.setdefault((schema,table),set()).add(column.lower())
    counts={k:sum(k in table.lower() for (_,table) in grouped) for k in KEYWORDS}
    candidate_count=0
    for columns in grouped.values():
        if all(any(alias in columns for alias in choices) for choices in REQUIRED.values()):
            candidate_count+=1
    return {"status":"READ_ONLY_LEDGER_SCHEMA_ASSESSMENT",
        "candidate_table_count":len(grouped),
        "fill_capable_table_count":candidate_count,
        "name_category_counts":counts,
        "durable_fill_ledger_verified":False,
        "ledger_rows_inspected":0,
        "account_history_verified":False,
        "independent_reconciliation_verified":False,
        "entry_permitted":False,"execution_enabled":False,
        "broker_writes":0,"database_writes":0}

def main():
    import psycopg
    url=os.environ["INTRADAY_DATABASE_URL"]
    with psycopg.connect(url,connect_timeout=10,options="-c default_transaction_read_only=on") as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT c.table_schema,c.table_name,c.column_name
                FROM information_schema.columns c
                JOIN information_schema.tables t
                  ON t.table_schema=c.table_schema AND t.table_name=c.table_name
                WHERE t.table_type='BASE TABLE'
                  AND c.table_schema NOT IN ('pg_catalog','information_schema')
                ORDER BY c.table_schema,c.table_name,c.ordinal_position""")
            rows=cur.fetchall()
    print(json.dumps(assess(rows),sort_keys=True))

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print("READ_ONLY_SCHEMA_ASSESSMENT_BLOCKED:",type(exc).__name__)
        sys.exit(1)
