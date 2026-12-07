"""Read-only production migration preflight; never applies DDL or grants."""
import json
import os
import sys

EXPECTED = {
 "id","observed_at","source","healthy","account_identity_verified",
 "broker_snapshot_complete","durable_intents_verified","account_history_complete",
 "position_attribution_certified","unmatched_fills","unattributed_positions","details"
}

def evaluate(*, schema_exists, existing_columns, table_exists, can_create_schema, can_create_table):
    if any(type(v) is not bool for v in (schema_exists,table_exists,can_create_schema,can_create_table)):
        raise ValueError("invalid_preflight_flags")
    if not isinstance(existing_columns,(list,set,tuple)) or any(not isinstance(v,str) for v in existing_columns):
        raise ValueError("invalid_columns")
    missing=sorted(EXPECTED-set(existing_columns)) if table_exists else []
    blockers=[]
    if table_exists and missing: blockers.append("existing_table_incompatible")
    if table_exists and not schema_exists: blockers.append("inconsistent_catalog")
    if not schema_exists: blockers.append("schema_absent")
    if not table_exists: blockers.append("heartbeat_table_absent")
    # Privileges are advisory only: they do not authorize migration or trading.
    return {"status":"READ_ONLY_MIGRATION_PREFLIGHT","schema_exists":schema_exists,
            "heartbeat_table_exists":table_exists,"missing_required_columns":missing,
            "schema_create_privilege":can_create_schema,
            "table_create_privilege":can_create_table,
            "blockers":blockers,"migration_authorized":False,
            "migration_applied":False,"independent_reconciliation_verified":False,
            "execution_enabled":False,"entry_permitted":False,
            "database_writes":0,"broker_writes":0}

def inspect(db_url):
    import psycopg
    with psycopg.connect(db_url,connect_timeout=8,sslmode="require") as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='intraday_paper'),
                to_regclass('intraday_paper.reconciliation_heartbeats') IS NOT NULL,
                has_database_privilege(current_user,current_database(),'CREATE'),
                CASE WHEN EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='intraday_paper')
                THEN has_schema_privilege(current_user,'intraday_paper','CREATE')
                ELSE false END""")
            flags=cur.fetchone()
            if flags is None or len(flags)!=4: raise ValueError("catalog_unreadable")
            cur.execute("""SELECT column_name FROM information_schema.columns
                WHERE table_schema='intraday_paper' AND table_name='reconciliation_heartbeats'""")
            columns=[r[0] for r in cur.fetchall()]
            return evaluate(schema_exists=flags[0],table_exists=flags[1],
                can_create_schema=flags[2],can_create_table=flags[3],existing_columns=columns)

def main():
    url=os.environ.get("INTRADAY_DATABASE_URL")
    if not url:
        print(json.dumps({"status":"BLOCKED","reason":"database_secret_missing","execution_enabled":False}))
        return 2
    try:
        print(json.dumps(inspect(url),sort_keys=True))
        return 0
    except Exception as exc:
        print(json.dumps({"status":"BLOCKED","reason":type(exc).__name__,
            "execution_enabled":False,"entry_permitted":False},sort_keys=True))
        return 3

if __name__=="__main__":sys.exit(main())
