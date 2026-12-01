"""Read-only effective privilege inventory for the shared Supabase intraday schema."""
import json,os,sys
if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("SHARED_PRIVILEGE_AUDIT")!="YES":
 sys.exit("BLOCKED: safety guard")
url=os.getenv("INTRADAY_DATABASE_URL")
if not url:sys.exit("BLOCKED: database secret missing")
import psycopg
try:
 with psycopg.connect(url,sslmode="require",connect_timeout=10,
   options="-c default_transaction_read_only=on -c statement_timeout=8000") as conn:
  with conn.cursor() as c:
   c.execute("SET TRANSACTION READ ONLY")
   c.execute("SELECT current_setting('transaction_read_only')")
   if c.fetchone()[0]!="on":raise RuntimeError("not_read_only")
   c.execute("""SELECT rolname,rolsuper,rolbypassrls,rolcanlogin
     FROM pg_roles WHERE rolname IN ('postgres','anon','authenticated','service_role','intraday_paper_runtime')
     ORDER BY rolname""")
   roles=[dict(name=n,superuser=s,bypassrls=b,login=l) for n,s,b,l in c.fetchall()]
   c.execute("""SELECT r.rolname,m.roleid::regrole::text,m.inherit_option,m.set_option
     FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
     WHERE r.rolname IN ('postgres','anon','authenticated','service_role','intraday_paper_runtime')
     ORDER BY r.rolname,m.roleid::regrole::text""")
   memberships=[dict(member=n,granted_role=g,inherit=i,can_set_role=s) for n,g,i,s in c.fetchall()]
   c.execute("""SELECT r.rolname,
     has_schema_privilege(r.oid,n.oid,'USAGE'),
     has_schema_privilege(r.oid,n.oid,'CREATE')
     FROM pg_roles r CROSS JOIN pg_namespace n
     WHERE n.nspname='intraday_paper'
     AND r.rolname IN ('postgres','anon','authenticated','service_role','intraday_paper_runtime')
     ORDER BY r.rolname""")
   schemas=[dict(role=n,usage=u,create=cr) for n,u,cr in c.fetchall()]
   c.execute("""SELECT r.rolname,c.relname,
     has_table_privilege(r.oid,c.oid,'SELECT'),
     has_table_privilege(r.oid,c.oid,'INSERT'),
     has_table_privilege(r.oid,c.oid,'UPDATE'),
     has_table_privilege(r.oid,c.oid,'DELETE'),
     has_table_privilege(r.oid,c.oid,'TRUNCATE'),
     has_table_privilege(r.oid,c.oid,'REFERENCES'),
     has_table_privilege(r.oid,c.oid,'TRIGGER')
     FROM pg_roles r JOIN pg_class c ON true JOIN pg_namespace n ON n.oid=c.relnamespace
     WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
     AND r.rolname IN ('postgres','anon','authenticated','service_role','intraday_paper_runtime')
     ORDER BY r.rolname,c.relname""")
   tables=[dict(role=r,table=t,select=se,insert=i,update=u,delete=d,
    truncate=tr,references=rf,trigger=tg) for r,t,se,i,u,d,tr,rf,tg in c.fetchall()]
   c.execute("""SELECT r.rolname,c.relname,
     has_sequence_privilege(r.oid,c.oid,'USAGE'),
     has_sequence_privilege(r.oid,c.oid,'SELECT'),
     has_sequence_privilege(r.oid,c.oid,'UPDATE')
     FROM pg_roles r JOIN pg_class c ON true JOIN pg_namespace n ON n.oid=c.relnamespace
     WHERE n.nspname='intraday_paper' AND c.relkind='S'
     AND r.rolname IN ('postgres','anon','authenticated','service_role','intraday_paper_runtime')
     ORDER BY r.rolname,c.relname""")
   sequences=[dict(role=r,sequence=n,usage=u,select=s,update=up) for r,n,u,s,up in c.fetchall()]
   c.execute("""SELECT defaclrole::regrole::text,COALESCE(n.nspname,'(global)'),
     defaclobjtype,
     COALESCE(array_to_string(defaclacl,','),'(null)')
     FROM pg_default_acl d LEFT JOIN pg_namespace n ON n.oid=d.defaclnamespace
     WHERE n.nspname='intraday_paper' OR n.nspname IS NULL
     ORDER BY 1,2,3""")
   defaults=[dict(owner=o,schema=s,object_type=t,acl=a) for o,s,t,a in c.fetchall()]
   print(json.dumps(dict(mode="read_only",roles=roles,memberships=memberships,
    schema_privileges=schemas,table_privileges=tables,sequence_privileges=sequences,
    default_privileges=defaults,backup_restore_verified=False,
    production_migration_allowed=False,broker_orders=0),default=str))
   print("AUDIT ONLY: effective privileges, no row data, writes, or broker credentials")
except Exception as exc:
 print("BLOCKED: shared privilege audit failed",type(exc).__name__,"SQLSTATE:",getattr(exc,"sqlstate",None))
 sys.exit(1)
