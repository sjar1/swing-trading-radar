"""Aggregate-only production privilege graph review. No production writes."""
import json,os,sys
import psycopg
def run(url):
 if not url or "localhost" in url:raise RuntimeError("expected_supabase_connection")
 out={"read_only":True,"orders_enabled":False,"production_write":False,"certified":False,"blockers":[]}
 with psycopg.connect(url,connect_timeout=10,options="-c default_transaction_read_only=on -c statement_timeout=8000") as conn:
  with conn.transaction():
   with conn.cursor() as c:
    c.execute("SET TRANSACTION READ ONLY")
    if c.execute("SHOW transaction_read_only").fetchone()[0]!="on":raise RuntimeError("not_readonly")
    c.execute("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
      AND EXISTS (SELECT 1 FROM pg_roles r WHERE r.oid=c.relowner AND (r.rolsuper OR r.rolbypassrls))""")
    out["tables_owned_by_privileged_roles"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_auth_members m JOIN pg_roles member ON member.oid=m.member
      JOIN pg_roles parent ON parent.oid=m.roleid
      WHERE parent.rolsuper OR parent.rolbypassrls""")
    out["privileged_role_membership_edges"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
      AND NOT c.relforcerowsecurity""")
    out["intraday_tables_without_forced_rls"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_policies WHERE schemaname='intraday_paper'""")
    out["intraday_policy_count"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
      AND has_table_privilege('anon',c.oid,'SELECT,INSERT,UPDATE,DELETE')""")
    out["anon_accessible_tables"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
      AND has_table_privilege('authenticated',c.oid,'SELECT,INSERT,UPDATE,DELETE')""")
    out["authenticated_accessible_tables"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
      WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
      AND has_table_privilege('service_role',c.oid,'SELECT,INSERT,UPDATE,DELETE')""")
    out["service_role_accessible_tables"]=c.fetchone()[0]
    c.execute("""SELECT count(*) FROM pg_default_acl WHERE defaclnamespace IN
      (SELECT oid FROM pg_namespace WHERE nspname='intraday_paper')""")
    out["intraday_default_acl_entries"]=c.fetchone()[0]
 if out["tables_owned_by_privileged_roles"]:out["blockers"].append("privileged_table_ownership_review")
 if out["privileged_role_membership_edges"]:out["blockers"].append("privileged_role_membership_review")
 if out["intraday_tables_without_forced_rls"]:out["blockers"].append("forced_rls_not_enabled")
 out["blockers"]+=["identity_mapping_not_verified","backup_restore_not_verified","production_migration_not_authorized"]
 return out
if __name__=="__main__":
 if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("INTRADAY_PRODUCTION_READONLY_INVENTORY")!="YES":raise SystemExit("safety_guard_failed")
 try:print(json.dumps(run(os.getenv("INTRADAY_DATABASE_URL","")),sort_keys=True))
 except Exception:
  print("READ_ONLY_PRIVILEGE_REVIEW_FAILED; inspect connectivity privately",file=sys.stderr)
  sys.exit(1)
