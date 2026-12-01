"""Bounded, aggregate-only Supabase inventory. Never changes production data."""
import json,os,sys
import psycopg
from intraday_production_schema_guard import EXPECTED
def run(url):
 if not url or "localhost" in url: raise RuntimeError("production_connection_required")
 result={"mode":"read_only","production_changes":False,"paper_orders":False,
         "backup_pitr":"UNVERIFIED_CONTROL_PLANE_REQUIRED","restore_drill":"NOT_PERFORMED",
         "schema_compatible":False,"blockers":[]}
 with psycopg.connect(url,connect_timeout=10,options="-c default_transaction_read_only=on -c statement_timeout=8000",autocommit=False) as conn:
  with conn.transaction():
   with conn.cursor() as c:
    c.execute("SET TRANSACTION READ ONLY")
    c.execute("SELECT current_setting('transaction_read_only')")
    if c.fetchone()[0]!="on":raise RuntimeError("read_only_guard_failed")
    c.execute("""SELECT table_name,column_name,data_type,is_nullable FROM information_schema.columns
       WHERE table_schema='intraday_paper'""")
    rows=c.fetchall()
    found={}
    for table,col,typ,nullable in rows:found.setdefault(table,{})[col]=(typ,nullable)
    missing=0;drift=0
    for table,columns in EXPECTED.items():
     if table not in found:missing+=1;continue
     for col,typ in columns.items():
      value=found[table].get(col)
      if value!=(typ,"NO"):drift+=1
     if set(found[table])!=set(columns):drift+=1
    result["candidate_table_count"]=len(EXPECTED)
    result["candidate_missing_tables"]=missing
    result["candidate_column_drift_count"]=drift
    result["schema_compatible"]=missing==0 and drift==0
    c.execute("""SELECT count(*) FILTER (WHERE c.relrowsecurity),
      count(*) FILTER (WHERE c.relforcerowsecurity),count(*)
      FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')""")
    enabled,forced,total=c.fetchone()
    result["intraday_table_count"]=total
    result["rls_enabled_table_count"]=enabled
    result["rls_forced_table_count"]=forced
    c.execute("""SELECT count(*) FROM pg_roles WHERE rolbypassrls OR rolsuper""")
    result["cluster_privileged_role_count"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM information_schema.role_table_grants
      WHERE table_schema='intraday_paper' AND grantee IN ('PUBLIC','anon','authenticated')""")
    result["public_anon_authenticated_grant_count"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_policies WHERE schemaname='intraday_paper'""")
    result["intraday_policy_count"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
      WHERE n.nspname='intraday_paper' AND p.prosecdef""")
    result["security_definer_function_count"]=c.fetchone()[0]
 if not result["schema_compatible"]:result["blockers"].append("candidate_schema_missing_or_incompatible")
 if result["public_anon_authenticated_grant_count"]:result["blockers"].append("broad_grants_require_review")
 result["blockers"]+=["production_role_membership_and_owner_review_required","authenticated_producer_identity_unverified",
                     "backup_pitr_unverified","restore_drill_unverified","production_migration_not_authorized"]
 return result
if __name__=="__main__":
 if os.environ.get("INTRADAY_PAPER_ORDERS")!="0":raise SystemExit("paper_orders_must_be_disabled")
 if os.environ.get("INTRADAY_PRODUCTION_READONLY_INVENTORY")!="YES":raise SystemExit("explicit_readonly_inventory_guard_required")
 try:
  report=run(os.environ.get("INTRADAY_DATABASE_URL",""))
  print(json.dumps(report,sort_keys=True))
 except Exception:
  # Do not print exceptions: connection errors can contain host/user metadata.
  print("READ_ONLY_INVENTORY_FAILED: inspect secret configuration and connectivity privately",file=sys.stderr)
  raise SystemExit(1)
