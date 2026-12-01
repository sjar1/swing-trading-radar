"""Read-only RLS policy and runtime-role diagnostic for isolated intraday ledger."""
import os
import sys

TABLES=("order_intents","order_events")

def inspect(conn):
    with conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("""SELECT current_user, r.rolsuper, r.rolbypassrls
                       FROM pg_roles r WHERE r.rolname=current_user""")
        role=cur.fetchone()
        if not role:
            raise ValueError("role_not_found")
        cur.execute("""SELECT c.relname,c.relrowsecurity,c.relforcerowsecurity,
                              pg_get_userbyid(c.relowner)=current_user AS role_owns_table
                       FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                       WHERE n.nspname='intraday_paper'
                         AND c.relname IN ('order_intents','order_events')
                         AND c.relkind IN ('r','p')""")
        tables={name:(rls,force,owns) for name,rls,force,owns in cur.fetchall()}
        cur.execute("""SELECT tablename,cmd,roles,qual,with_check
                       FROM pg_policies WHERE schemaname='intraday_paper'
                         AND tablename IN ('order_intents','order_events')""")
        policies=cur.fetchall()
        result={}
        for table in TABLES:
            if table not in tables:
                result[table]={"table_present":False}
                continue
            rls,force,owns=tables[table]
            matching=[p for p in policies if p[0]==table]
            result[table]={
                "table_present":True,"rls_enabled":rls,"force_rls":force,
                "policy_count":len(matching),
                "select_policy_count":sum(1 for p in matching if p[1] in ("SELECT","ALL")),
                "insert_policy_count":sum(1 for p in matching if p[1] in ("INSERT","ALL")),
                "select_grant":bool(cur.execute(
                    "SELECT has_table_privilege(current_user,%s,'SELECT')",
                    (f"intraday_paper.{table}",)).fetchone()[0]),
                "insert_grant":bool(cur.execute(
                    "SELECT has_table_privilege(current_user,%s,'INSERT')",
                    (f"intraday_paper.{table}",)).fetchone()[0]),
                "owner_bypass_possible":bool(owns and not force),
            }
    return {"role_is_superuser":bool(role[1]),"role_can_bypass_rls":bool(role[2]),"tables":result}

if __name__=="__main__":
    if os.environ.get("INTRADAY_PAPER_ORDERS")!="0" or os.environ.get("INTRADAY_RLS_PROBE")!="YES":
        sys.exit("BLOCKED: read-only diagnostic required")
    url=os.environ.get("INTRADAY_DATABASE_URL")
    if not url:
        sys.exit("BLOCKED: missing database secret")
    try:
        import psycopg
        with psycopg.connect(url,connect_timeout=8,sslmode="require") as conn:
            result=inspect(conn)
        print("Runtime role superuser:",result["role_is_superuser"])
        print("Runtime role BYPASSRLS:",result["role_can_bypass_rls"])
        for name,details in result["tables"].items():
            print(name,details)
        print("Policy expressions, tenant isolation, backup restoration, writes and execution: NOT VERIFIED")
        if result["role_is_superuser"] or result["role_can_bypass_rls"]:
            sys.exit("BLOCKED: runtime role bypasses row-level security")
        if any(not x.get("table_present") or not x.get("rls_enabled") or x.get("owner_bypass_possible") or x.get("select_policy_count",0)<1 or not x.get("select_grant") for x in result["tables"].values()):
            sys.exit("BLOCKED: RLS visibility prerequisites missing")
    except Exception:
        print("BLOCKED: RLS inspection failed; no changes made")
        sys.exit(1)
