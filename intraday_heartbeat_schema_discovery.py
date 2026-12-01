"""Read-only discovery of Supabase heartbeat storage; no assumed table names.

Schema metadata alone cannot prove a heartbeat exists or is fresh.
"""
import json
import os
import sys

CANDIDATE_TERMS = ("heartbeat", "reconcil", "monitor", "health")
TIME_TERMS = ("observed_at", "heartbeat_at", "checked_at", "updated_at", "created_at", "last_seen_at")

def summarize(columns):
    if not isinstance(columns, list):
        raise ValueError("invalid_schema_metadata")
    by_table = {}
    for row in columns:
        if not isinstance(row, (tuple, list)) or len(row) != 2 or not all(isinstance(v, str) for v in row):
            raise ValueError("invalid_schema_row")
        table, column = row
        if not table or not column:
            raise ValueError("invalid_schema_row")
        by_table.setdefault(table, set()).add(column)
    candidates = []
    for table, fields in sorted(by_table.items()):
        if any(term in table.lower() for term in CANDIDATE_TERMS) or any(any(term in field.lower() for term in CANDIDATE_TERMS) for field in fields):
            candidates.append({"table": table, "timestamp_columns": sorted(fields.intersection(TIME_TERMS)),
                               "has_reconciliation_indicator": any("reconcil" in f.lower() for f in fields) or "reconcil" in table.lower()})
    return {"status": "HEARTBEAT_SCHEMA_DISCOVERY_ONLY", "candidate_tables": candidates,
            "persisted_heartbeat_verified": False, "heartbeat_freshness_verified": False,
            "independent_reconciliation_verified": False, "entry_permitted": False,
            "execution_enabled": False, "broker_writes": 0, "database_writes": 0}

def main():
    if not os.environ.get("INTRADAY_DATABASE_URL"):
        print(json.dumps({"status":"BLOCKED","reason":"database_secret_missing","execution_enabled":False}))
        return 2
    try:
        import psycopg
        with psycopg.connect(os.environ["INTRADAY_DATABASE_URL"], connect_timeout=8, sslmode="require") as conn:
            with conn.cursor() as cur:
                cur.execute("SET TRANSACTION READ ONLY")
                cur.execute("SELECT table_name,column_name FROM information_schema.columns WHERE table_schema='intraday_paper' ORDER BY table_name,column_name")
                result = summarize(cur.fetchall())
        print(json.dumps(result, sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","reason":type(exc).__name__,"execution_enabled":False,"entry_permitted":False}, sort_keys=True))
        return 3

if __name__ == "__main__":
    sys.exit(main())
