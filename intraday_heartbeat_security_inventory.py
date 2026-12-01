"""Read-only inventory of heartbeat deployment security prerequisites.

This is an inventory, not an authorization or a proof of backup readiness.
"""
import json
import os
import sys

def evaluate(*, schema_exists, table_exists, schema_owner, current_role, schema_create, table_select, table_insert, table_update, table_delete, rls_enabled, rls_forced, policy_count):
    flags=(schema_exists,table_exists,schema_create,table_select,table_insert,table_update,table_delete,rls_enabled,rls_forced)
    if any(type(v) is not bool for v in flags) or type(policy_count) is not int or policy_count<0:
        raise ValueError("invalid_security_metadata")
    blockers=[]
    if not schema_exists: blockers.append("schema_missing")
    if not table_exists: blockers.append("heartbeat_table_missing")
    if table_exists and not rls_enabled: blockers.append("heartbeat_rls_not_enabled")
    if table_exists and table_insert: blockers.append("inspection_role_can_insert")
    if table_exists and table_update: blockers.append("inspection_role_can_update")
    if table_exists and table_delete: blockers.append("inspection_role_can_delete")
    # Never output role names or owner identities.
    return {"status":"READ_ONLY_SECURITY_INVENTORY","schema_exists":schema_exists,
        "heartbeat_table_exists":table_exists,"schema_create_privilege":schema_create,
        "table_select_privilege":table_select,"table_insert_privilege":table_insert,
        "table_update_privilege":table_update,"table_delete_privilege":table_delete,
        "rls_enabled":rls_enabled,"rls_forced":rls_forced,"rls_policy_count":policy_count,
        "owner_identity_redacted":True,"blockers":blockers,
        "backup_verified":False,"writer_authenticity_verified":False,
        "migration_authorized":False,"execution_enabled":False,"entry_permitted":False,
        "database_writes":0,"broker_writes":0}

def inspect(url):
    import psycopg
    with psycopg.connect(url,connect_timeout=8,sslmode="require") as conn:
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION READ ONLY")
            cur.execute("""SELECT EXISTS(SELECT 1 FROM pg_namespace WHERE nspname='intraday_paper'),
                to_regclass('intraday_paper.reconciliation_heartbeats') IS NOT NULL,
                has_schema_privilege(current_user,'intraday_paper','CREATE')""")
            schema_exists,table_exists,schema_create=cur.fetchone()
            values={"schema_exists":schema_exists,"table_exists":table_exists,
                    "schema_owner":"","current_role":"","schema_create":schema_create,
                    "table_select":False,"table_insert":False,"table_update":False,"table_delete":False,
                    "rls_enabled":False,"rls_forced":False,"policy_count":0}
            if table_exists:
                cur.execute("""SELECT c.relrowsecurity,c.relforcerowsecurity,
                    has_table_privilege(current_user,c.oid,'SELECT'),
                    has_table_privilege(current_user,c.oid,'INSERT'),
                    has_table_privilege(current_user,c.oid,'UPDATE'),
                    has_table_privilege(current_user,c.oid,'DELETE'),
                    (SELECT count(*)::integer FROM pg_policy WHERE polrelid=c.oid)
                    FROM pg_class c WHERE c.oid='intraday_paper.reconciliation_heartbeats'::regclass""")
                row=cur.fetchone()
                if row is None: raise ValueError("table_catalog_missing")
                values.update(zip(("rls_enabled","rls_forced","table_select","table_insert",
                                   "table_update","table_delete","policy_count"),row))
            return evaluate(**values)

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
