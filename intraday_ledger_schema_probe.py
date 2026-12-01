"""Read-only, fail-closed second PAPER ledger schema readiness diagnostic.

Checks metadata only. Does not certify recovery, backups, RLS policies or broker fills.
"""
import os
import sys

REQUIRED = {
    "order_intents": {"client_order_id", "symbol", "broker_order_id", "state", "session_date"},
    "order_events": {"id", "client_order_id", "broker_order_id", "broker_status", "event_at", "payload"},
}

def check(connection):
    with connection.cursor() as cur:
        cur.execute("""
            SELECT table_name, column_name FROM information_schema.columns
            WHERE table_schema = 'intraday_paper'
              AND table_name IN ('order_intents', 'order_events')
        """)
        columns = {}
        for table, column in cur.fetchall():
            columns.setdefault(table, set()).add(column)
        cur.execute("""
            SELECT c.relname, c.relrowsecurity
            FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
            WHERE n.nspname='intraday_paper' AND c.relname IN ('order_intents','order_events')
              AND c.relkind IN ('r','p')
        """)
        rls = dict(cur.fetchall())
    missing = {table: sorted(wanted-columns.get(table,set()))
               for table,wanted in REQUIRED.items()
               if wanted-columns.get(table,set())}
    return {"required_tables_present": not missing, "missing_columns": missing,
            "rls_enabled_for_tables": {t: rls.get(t,False) for t in REQUIRED},
            "backup_verified": False, "fill_reconciled": False,
            "execution_enabled": False, "certified": False}

if __name__ == "__main__":
    if os.environ.get("INTRADAY_PAPER_ORDERS") != "0" or os.environ.get("INTRADAY_LEDGER_SCHEMA_PROBE") != "YES":
        sys.exit("BLOCKED: read-only mode required")
    url=os.environ.get("INTRADAY_DATABASE_URL","")
    if not url:
        sys.exit("BLOCKED: INTRADAY_DATABASE_URL secret is not configured")
    try:
        import psycopg
        with psycopg.connect(url,connect_timeout=8,sslmode="require") as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            result=check(conn)
        print("Second PAPER ledger schema present:",result["required_tables_present"])
        print("Missing required schema fields:",result["missing_columns"])
        print("RLS enabled (not policy-verified):",result["rls_enabled_for_tables"])
        print("Backups, fill reconciliation, execution: NOT VERIFIED")
        if not result["required_tables_present"]:
            sys.exit(1)
    except Exception:
        print("BLOCKED: second PAPER ledger schema probe failed (connection details withheld)")
        sys.exit(1)
