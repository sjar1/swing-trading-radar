"""Read-only metadata audit for SECOND PAPER migration readiness."""
import json,os,sys
if os.getenv("INTRADAY_PAPER_ORDERS")!="0" or os.getenv("INTRADAY_READINESS_AUDIT")!="YES":
 sys.exit("BLOCKED: read-only audit guard")
if not os.getenv("INTRADAY_DATABASE_URL"):sys.exit("BLOCKED: missing intraday database URL")
try:
 import psycopg
 with psycopg.connect(os.environ["INTRADAY_DATABASE_URL"],sslmode="require",connect_timeout=8) as conn:
  with conn.cursor() as c:
   c.execute("SET TRANSACTION READ ONLY")
   c.execute("""SELECT c.relname,c.relkind,c.relrowsecurity,c.relforcerowsecurity,
    pg_get_userbyid(c.relowner) = current_user
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p','S','v','m')
    ORDER BY c.relname""")
   objects=[dict(name=n,kind=k,rls=r,force_rls=f,owned_by_current_role=o) for n,k,r,f,o in c.fetchall()]
   c.execute("""SELECT table_name,privilege_type,grantee
    FROM information_schema.role_table_grants
    WHERE table_schema='intraday_paper' AND grantee IN ('PUBLIC',current_user)
    ORDER BY table_name,grantee,privilege_type""")
   grants=[dict(table=t,privilege=p,grantee=g) for t,p,g in c.fetchall()]
   c.execute("""SELECT c.relname,a.attname,pg_get_expr(d.adbin,d.adrelid)
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    JOIN pg_attribute a ON a.attrelid=c.oid AND a.attnum>0
    JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum
    WHERE n.nspname='intraday_paper' AND c.relkind IN ('r','p')
    ORDER BY c.relname,a.attnum""")
   defaults=[dict(table=t,column=a,expression=e) for t,a,e in c.fetchall()]
   c.execute("""SELECT c.relname,pg_get_userbyid(c.relowner)=current_user
    FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
    WHERE n.nspname='intraday_paper' AND c.relkind='S'""")
   sequences=[dict(name=n,owned_by_current_role=o) for n,o in c.fetchall()]
   c.execute("""SELECT r.rolname FROM pg_roles r
    JOIN pg_auth_members m ON m.roleid=r.oid
    WHERE m.member=current_user::regrole ORDER BY r.rolname""")
   memberships=[x[0] for x in c.fetchall()]
 print(json.dumps(dict(objects=objects,grants=grants,column_defaults=defaults,
  sequences=sequences,current_role_memberships=memberships,
  backup_restore_verified=False,database_exclusivity_independently_verified=False,
  database_writes=0,broker_writes=0,execution_enabled=False),sort_keys=True))
 print("READ ONLY: does not inspect secret values, backup state, or broker credentials")
except Exception:
 print("BLOCKED: metadata audit failed")
 sys.exit(1)
